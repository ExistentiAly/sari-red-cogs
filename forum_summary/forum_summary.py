import discord
from redbot.core import commands, Config
from discord.ext import tasks
import datetime
try:
    import zoneinfo
except ImportError:
    from backports import zoneinfo
from typing import Optional, List, Dict

class ForumSummary(commands.Cog):
    """Periodically summarizes active and new threads in forum channels."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=2738491024)
        default_guild = {
            "forums": {}, # forum_id: {announcement_channel_id: {schedule: str, time: str, last_run: timestamp}}
            "timezone": "UTC",
            "weekly_day": 0, # Monday=0, Sunday=6
        }
        self.config.register_guild(**default_guild)
        self.summary_task.start()

    def cog_unload(self):
        self.summary_task.cancel()

    @tasks.loop(minutes=1)
    async def summary_task(self):
        import re
        all_guilds = await self.config.all_guilds()
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        
        for guild_id, settings in all_guilds.items():
            guild = self.bot.get_guild(guild_id)
            if not guild:
                continue
            
            guild_tz_name = settings.get("timezone", "UTC")
            try:
                guild_tz = zoneinfo.ZoneInfo(guild_tz_name)
            except Exception:
                guild_tz = datetime.timezone.utc

            forums_data = settings.get("forums", {})
            for forum_id_str, channels in forums_data.items():
                forum_id = int(forum_id_str)
                forum_channel = guild.get_channel(forum_id)
                if not isinstance(forum_channel, discord.ForumChannel):
                    continue
                
                for channel_id_str, config in channels.items():
                    schedule = config.get("schedule", "daily")
                    last_run_ts = config.get("last_run", 0)
                    last_run_utc = datetime.datetime.fromtimestamp(last_run_ts, datetime.timezone.utc)
                    
                    time_str = config.get("time", "00:00")
                    match = re.match(r"^(\d{2}):(\d{2})(.*)$", time_str)
                    if not match:
                        continue
                    
                    target_hour = int(match.group(1))
                    target_minute = int(match.group(2))
                    # Backward compatibility for old time format with embedded timezone
                    tz_suffix = match.group(3)
                    if tz_suffix:
                        try:
                            tz = zoneinfo.ZoneInfo(tz_suffix)
                        except Exception:
                            tz = guild_tz
                    else:
                        tz = guild_tz

                    # Get current time in target timezone
                    now_tz = now_utc.astimezone(tz)
                    
                    # Calculate the most recent scheduled time
                    scheduled_today = now_tz.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
                    if schedule == "daily":
                        if now_tz >= scheduled_today:
                            current_scheduled_tz = scheduled_today
                        else:
                            current_scheduled_tz = scheduled_today - datetime.timedelta(days=1)
                    else: # weekly
                        guild_weekly_day = settings.get("weekly_day", 0)
                        days_back = now_tz.weekday() - guild_weekly_day
                        if days_back < 0:
                            days_back += 7
                        
                        current_scheduled_tz = scheduled_today - datetime.timedelta(days=days_back)
                        if current_scheduled_tz > now_tz:
                            current_scheduled_tz -= datetime.timedelta(days=7)

                    current_scheduled_utc = current_scheduled_tz.astimezone(datetime.timezone.utc)

                    # Check if we are at or after the scheduled time AND last_run was before it
                    if now_utc >= current_scheduled_utc and last_run_utc < current_scheduled_utc:
                        target_channel = guild.get_channel(int(channel_id_str))
                        if target_channel and isinstance(target_channel, discord.TextChannel):
                            # For the summary window, we still want to use the period since the previous expected run
                            # or just use last_run_utc which should be the start of the window.
                            await self.send_summary(forum_channel, target_channel, last_run_utc)
                        
                        # Update last_run to the current scheduled time to maintain consistent windows
                        # and avoid double triggers if the loop runs again within the same minute.
                        async with self.config.guild(guild).forums() as forums:
                            forums[forum_id_str][channel_id_str]["last_run"] = current_scheduled_utc.timestamp()

    async def _get_post_count(self, thread: discord.Thread, after: datetime.datetime) -> int:
        """Returns the number of messages in a thread after a certain time."""
        # Check last_message_id first for optimization
        if hasattr(thread, "last_message_id") and thread.last_message_id:
            # Snowflake to datetime conversion
            last_msg_time = discord.utils.snowflake_time(thread.last_message_id)
            if last_msg_time <= after:
                return 0

        count = 0
        try:
            async for _ in thread.history(after=after, limit=None):
                count += 1
        except Exception:
            pass
        return count

    async def send_summary(self, forum: discord.ForumChannel, target_channel: discord.abc.Messageable, last_run: datetime.datetime):
        # Fetch active and new threads
        new_threads = []
        active_threads = []
        
        # Look through both archived and active threads
        # Note: forum.threads only gets active ones
        # We might need to check archived if they were created and archived within the period
        
        # Active threads
        for thread in forum.threads:
            if thread.created_at > last_run:
                new_threads.append(thread)
            else:
                # For threads created before last_run, check if they had new messages
                count = await self._get_post_count(thread, last_run)
                if count > 0:
                    active_threads.append(thread)
        
        # Archived threads
        try:
            async for thread in forum.archived_threads(before=None):
                if thread.archive_timestamp < last_run:
                    # Archived threads are sorted by archive_timestamp descending.
                    # If this one was archived before last_run, all subsequent ones also were.
                    break
                
                if thread.created_at > last_run:
                    if thread not in new_threads:
                        new_threads.append(thread)
                else:
                    # thread.archive_timestamp >= last_run means it was active/archived recently
                    if thread not in active_threads:
                        active_threads.append(thread)
        except Exception:
            # Might fail due to permissions or other issues
            pass

        if not new_threads and not active_threads:
            try:
                await target_channel.send(f"No activity found for {forum.mention} since <t:{int(last_run.timestamp())}:f>.")
            except discord.Forbidden:
                pass
            return

        try:
            # We use multiple embeds if the total character count is too high
            embeds = []
            
            def create_new_embed(is_continuation=False):
                e = discord.Embed(
                    title=f"Forum Summary: {forum.name}" + (" (Continued)" if is_continuation else ""),
                    description=f"Activity since <t:{int(last_run.timestamp())}:f>" if not is_continuation else None,
                    color=discord.Color.blue(),
                    timestamp=datetime.datetime.now(datetime.timezone.utc)
                )
                return e

            current_embed = create_new_embed()
            embeds.append(current_embed)

            async def add_to_embed(name, lines):
                nonlocal current_embed
                field_content = ""
                first_field = True
                
                for line in lines:
                    if len(field_content) + len(line) + 1 > 1024:
                        # Add current field
                        field_name = name if first_field else f"{name} (cont.)"
                        
                        # Check if adding this field would exceed total embed limit (6000)
                        # A bit conservative: 1024 (field) + 256 (title/desc)
                        if len(current_embed) + len(field_name) + len(field_content) > 5500:
                            current_embed = create_new_embed(is_continuation=True)
                            embeds.append(current_embed)
                            first_field = True # Reset to original name for new embed
                            field_name = name
                        
                        current_embed.add_field(name=field_name, value=field_content, inline=False)
                        field_content = line + "\n"
                        first_field = False
                    else:
                        field_content += line + "\n"
                
                if field_content:
                    field_name = name if first_field else f"{name} (cont.)"
                    if len(current_embed) + len(field_name) + len(field_content) > 5500:
                        current_embed = create_new_embed(is_continuation=True)
                        embeds.append(current_embed)
                        field_name = name
                    current_embed.add_field(name=field_name, value=field_content, inline=False)

            if new_threads:
                new_threads_formatted = []
                # Remove the :10 limit to allow summarizing more threads, 
                # but we might want some reasonable limit to avoid spamming 100 embeds.
                # Let's increase it to 50 for now.
                for t in new_threads[:50]:
                    count = await self._get_post_count(t, last_run)
                    if count > 0:
                        new_threads_formatted.append(f"• {t.name} ([Link]({t.jump_url})) - {count} {'post' if count == 1 else 'posts'}")
                    else:
                        new_threads_formatted.append(f"• {t.name} ([Link]({t.jump_url}))")
                
                if len(new_threads) > 50:
                    new_threads_formatted.append(f"*...and {len(new_threads) - 50} more*")
                
                if new_threads_formatted:
                    await add_to_embed("New Threads", new_threads_formatted)

            if active_threads:
                unique_active = [t for t in active_threads if t not in new_threads]
                if unique_active:
                    active_threads_formatted = []
                    for t in unique_active[:50]:
                        count = await self._get_post_count(t, last_run)
                        active_threads_formatted.append(f"• {t.name} ([Link]({t.jump_url})) - {count} {'post' if count == 1 else 'posts'}")

                    if len(unique_active) > 50:
                        active_threads_formatted.append(f"*...and {len(unique_active) - 50} more*")
                    
                    if active_threads_formatted:
                        await add_to_embed("Active Threads", active_threads_formatted)

            for e in embeds:
                await target_channel.send(embed=e)
                
        except discord.Forbidden:
            pass
        except Exception:
            # Fallback for unexpected errors to avoid task death
            pass

    @commands.group(name="forumsummary")
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def forumsummary(self, ctx):
        """Settings for forum summary."""
        pass

    @forumsummary.command(name="timezone")
    async def set_timezone(self, ctx, tz: str):
        """
        Set the guild-level timezone for forum summaries.
        
        Use IANA timezone names (e.g., America/New_York).
        """
        try:
            zoneinfo.ZoneInfo(tz)
        except Exception:
            await ctx.send(f"Invalid timezone: `{tz}`. Please use IANA timezone names.")
            return

        await self.config.guild(ctx.guild).timezone.set(tz)
        await ctx.send(f"Guild timezone set to `{tz}`.")

    @forumsummary.command(name="weeklyday")
    async def set_weekly_day(self, ctx, day: str):
        """
        Set the guild-level day of the week for weekly summaries.
        
        `day` can be Monday-Sunday or 0-6 (0=Monday).
        """
        days = {
            "monday": 0, "mon": 0, "0": 0,
            "tuesday": 1, "tue": 1, "1": 1,
            "wednesday": 2, "wed": 2, "2": 2,
            "thursday": 3, "thu": 3, "3": 3,
            "friday": 4, "fri": 4, "4": 4,
            "saturday": 5, "sat": 5, "5": 5,
            "sunday": 6, "sun": 6, "6": 6
        }
        day_lower = day.lower()
        if day_lower not in days:
            await ctx.send("Invalid day. Please use Monday-Sunday or 0-6.")
            return
        
        day_num = days[day_lower]
        await self.config.guild(ctx.guild).weekly_day.set(day_num)
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        await ctx.send(f"Weekly summaries will now be posted on {day_names[day_num]}.")

    @forumsummary.command(name="add")
    async def add_summary(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel, schedule: str, time_str: str):
        """
        Add a forum summary.
        
        `schedule` should be 'daily' or 'weekly'.
        `time_str` should be in HH:MM format (e.g. 09:00).
        """
        schedule = schedule.lower()
        if schedule not in ["daily", "weekly"]:
            await ctx.send("Schedule must be 'daily' or 'weekly'.")
            return

        import re
        match = re.match(r"^([01]\d|2[0-3]):([0-5]\d)$", time_str)
        if not match:
            await ctx.send("Invalid time format. Please use HH:MM (e.g., 09:00).")
            return
        
        target_hour = int(match.group(1))
        target_minute = int(match.group(2))
        
        guild_settings = await self.config.guild(ctx.guild).all()
        guild_tz_name = guild_settings.get("timezone", "UTC")
        try:
            tz = zoneinfo.ZoneInfo(guild_tz_name)
        except Exception:
            tz = datetime.timezone.utc
            
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        now_tz = now_utc.astimezone(tz)
        
        # Calculate when the "next" run would be
        target_time_today = now_tz.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
        
        if schedule == "daily":
            # If target time today has already passed, next run is tomorrow.
            # But we want the "previous" run time to be the start of the window.
            if target_time_today <= now_tz:
                # Previous run was today at target_hour:target_minute
                last_run_tz = target_time_today
            else:
                # Previous run was yesterday at target_hour:target_minute
                last_run_tz = target_time_today - datetime.timedelta(days=1)
        else: # weekly
            guild_weekly_day = guild_settings.get("weekly_day", 0)
            # Find the most recent occurrence of target_hour:target_minute on guild_weekly_day
            days_back = now_tz.weekday() - guild_weekly_day
            if days_back < 0:
                days_back += 7
            
            last_run_tz = target_time_today - datetime.timedelta(days=days_back)
            if last_run_tz > now_tz:
                last_run_tz -= datetime.timedelta(days=7)

        last_run_timestamp = last_run_tz.astimezone(datetime.timezone.utc).timestamp()

        async with self.config.guild(ctx.guild).forums() as forums:
            f_id = str(forum.id)
            c_id = str(channel.id)
            if f_id not in forums:
                forums[f_id] = {}
            
            forums[f_id][c_id] = {
                "schedule": schedule,
                "time": time_str,
                "last_run": last_run_timestamp
            }
        
        await ctx.send(f"Summary set for {forum.mention} to {channel.mention} {schedule} at {time_str}.")

    @forumsummary.command(name="remove")
    async def remove_summary(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel):
        """Remove a forum summary."""
        async with self.config.guild(ctx.guild).forums() as forums:
            f_id = str(forum.id)
            c_id = str(channel.id)
            if f_id in forums and c_id in forums[f_id]:
                del forums[f_id][c_id]
                if not forums[f_id]:
                    del forums[f_id]
                await ctx.send(f"Removed summary for {forum.mention} to {channel.mention}.")
            else:
                await ctx.send("No summary found for this pair.")

    @forumsummary.command(name="list")
    async def list_summaries(self, ctx):
        """List configured forum summaries."""
        guild_settings = await self.config.guild(ctx.guild).all()
        forums_data = guild_settings.get("forums", {})
        guild_tz = guild_settings.get("timezone", "UTC")
        weekly_day_num = guild_settings.get("weekly_day", 0)
        day_names = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        weekly_day = day_names[weekly_day_num]
        
        if not forums_data:
            await ctx.send(f"No summaries configured. (TZ: {guild_tz}, Weekly Day: {weekly_day})")
            return
        
        text = f"**Forum Summaries** (TZ: {guild_tz}, Weekly Day: {weekly_day})\n"
        for f_id_str, channels in forums_data.items():
            forum = ctx.guild.get_channel(int(f_id_str))
            f_text = forum.mention if forum else f"ID: {f_id_str}"
            text += f"\n**Forum: {f_text}**\n"
            for c_id_str, config in channels.items():
                channel = ctx.guild.get_channel(int(c_id_str))
                c_text = channel.mention if channel else f"ID: {c_id_str}"
                schedule = config.get("schedule", "daily")
                time_str = config.get("time", "00:00")
                last_run = config.get("last_run")
                text += f"→ {c_text} ({schedule.capitalize()} at {time_str}, Last: <t:{int(last_run)}:R>)\n"
        
        await ctx.send(text)

    @forumsummary.command(name="test")
    async def test_summary(self, ctx, forum: discord.ForumChannel):
        """
        Test a forum summary.
        
        Outputs the activity summary for the given forum in the current channel.
        Uses the existing configuration parameters to determine the lookback window.
        """
        guild_settings = await self.config.guild(ctx.guild).all()
        forums_data = guild_settings.get("forums", {})
        guild_tz_name = guild_settings.get("timezone", "UTC")
        f_id = str(forum.id)
        
        if f_id not in forums_data or not forums_data[f_id]:
            await ctx.send(f"No summary configured for {forum.mention}. Please add one first to set the schedule.")
            return
            
        # Get the first configured summary for this forum
        first_channel_id = next(iter(forums_data[f_id]))
        config = forums_data[f_id][first_channel_id]
        schedule = config.get("schedule", "daily")
        time_str = config.get("time", "00:00")
        
        import re
        match = re.match(r"^(\d{2}):(\d{2})(.*)$", time_str)
        
        now_utc = datetime.datetime.now(datetime.timezone.utc)
        next_run_utc = None
        
        if match:
            target_hour = int(match.group(1))
            target_minute = int(match.group(2))
            tz_suffix = match.group(3)
            
            if tz_suffix:
                try:
                    tz = zoneinfo.ZoneInfo(tz_suffix)
                except Exception:
                    tz = zoneinfo.ZoneInfo(guild_tz_name)
            else:
                tz = zoneinfo.ZoneInfo(guild_tz_name)
            
            # Calculate the next scheduled summary time in the target timezone
            now_tz = now_utc.astimezone(tz)
            next_run_tz = now_tz.replace(hour=target_hour, minute=target_minute, second=0, microsecond=0)
            
            if schedule == "weekly":
                guild_weekly_day = guild_settings.get("weekly_day", 0)
                # Adjust to the next occurrence of guild_weekly_day
                days_ahead = guild_weekly_day - next_run_tz.weekday()
                if days_ahead < 0 or (days_ahead == 0 and next_run_tz <= now_tz):
                    days_ahead += 7
                next_run_tz += datetime.timedelta(days=days_ahead)
                
                # Convert back to UTC for consistent internal handling
                next_run_utc = next_run_tz.astimezone(datetime.timezone.utc)
                last_run = next_run_utc - datetime.timedelta(days=7)
            else:
                if next_run_tz <= now_tz:
                    next_run_tz += datetime.timedelta(days=1)
                
                # Convert back to UTC for consistent internal handling
                next_run_utc = next_run_tz.astimezone(datetime.timezone.utc)
                last_run = next_run_utc - datetime.timedelta(days=1)
        else:
            # Fallback
            last_run = now_utc - datetime.timedelta(days=1)
        
        if next_run_utc:
            await ctx.send(f"Generating test summary for {forum.mention} since <t:{int(last_run.timestamp())}:f> (based on next scheduled run at <t:{int(next_run_utc.timestamp())}:t>)...")
        else:
            await ctx.send(f"Generating test summary for {forum.mention}...")
        await self.send_summary(forum, ctx.channel, last_run)

    @summary_task.before_loop
    async def before_summary_task(self):
        await self.bot.wait_until_ready()
