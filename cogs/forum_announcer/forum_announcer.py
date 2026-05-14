from redbot.core import commands, Config
import discord

class ForumAnnouncer(commands.Cog):
    """Announces new forum topics in a registered text channel."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=2738491023)
        default_guild = {
            "forums": {}, # forum_id: {announcement_id: message}
            "announcement_message": "A new topic has been created in the forum: **{topic}**\n{link}"
        }
        self.config.register_guild(**default_guild)
        self.bot.loop.create_task(self._migrate_config())

    async def _migrate_config(self):
        """Migrate old configurations to the new systems."""
        all_guilds = await self.config.all_guilds()
        for guild_id, settings in all_guilds.items():
            # Step 1: forum_channel/announcement_channel -> channel_pairs
            forum_id = settings.get("forum_channel")
            announcement_id = settings.get("announcement_channel")
            if forum_id and announcement_id:
                async with self.config.guild_from_id(guild_id).channel_pairs() as pairs:
                    if str(forum_id) not in pairs:
                        pairs[str(forum_id)] = announcement_id
                
                await self.config.guild_from_id(guild_id).forum_channel.clear()
                await self.config.guild_from_id(guild_id).announcement_channel.clear()

            # Re-fetch settings for current guild to see if channel_pairs was just populated
            guild_settings = await self.config.guild_from_id(guild_id).all()
            channel_pairs = guild_settings.get("channel_pairs")
            
            # Step 2: channel_pairs -> forums
            if channel_pairs:
                async with self.config.guild_from_id(guild_id).forums() as forums:
                    global_msg = guild_settings.get("announcement_message")
                    for f_id, a_id in channel_pairs.items():
                        if f_id not in forums:
                            forums[f_id] = {}
                        if str(a_id) not in forums[f_id]:
                            forums[f_id][str(a_id)] = global_msg
                
                await self.config.guild_from_id(guild_id).channel_pairs.clear()

    @commands.group()
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def forumset(self, ctx):
        """Settings for forum announcer."""
        pass

    @forumset.command(name="setup")
    async def setup(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel):
        """Add an announcement channel for a forum."""
        guild = ctx.guild
        async with self.config.guild(guild).forums() as forums:
            if str(forum.id) not in forums:
                forums[str(forum.id)] = {}
            
            if str(channel.id) not in forums[str(forum.id)]:
                default_msg = await self.config.guild(guild).announcement_message()
                forums[str(forum.id)][str(channel.id)] = default_msg
                await ctx.send(f"Setup complete!\nMonitoring: {forum.mention}\nAnnouncing in: {channel.mention}")
            else:
                await ctx.send(f"Announcements for {forum.mention} are already being sent to {channel.mention}.")

    @forumset.command()
    async def remove(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel = None):
        """
        Remove a forum channel from monitoring.
        
        If a channel is provided, only that announcement channel is removed for the forum.
        If no channel is provided, all announcements for that forum are removed.
        """
        guild = ctx.guild
        async with self.config.guild(guild).forums() as forums:
            if str(forum.id) not in forums:
                await ctx.send(f"Forum {forum.mention} is not being monitored.")
                return
            
            if channel:
                if str(channel.id) in forums[str(forum.id)]:
                    del forums[str(forum.id)][str(channel.id)]
                    if not forums[str(forum.id)]:
                        del forums[str(forum.id)]
                    await ctx.send(f"Removed announcement in {channel.mention} for: {forum.mention}")
                else:
                    await ctx.send(f"No announcement set for {channel.mention} in {forum.mention}.")
            else:
                del forums[str(forum.id)]
                await ctx.send(f"Removed all monitoring for: {forum.mention}")

    @forumset.command()
    async def show(self, ctx):
        """Show current configuration for forum announcer."""
        guild_data = await self.config.guild(ctx.guild).all()
        forums_data = guild_data.get("forums", {})
        
        if not forums_data:
            await ctx.send("No forum channels are currently being monitored.")
            return

        text = "**Forum Announcer Settings**\n\n"
        for forum_id_str, announcements in forums_data.items():
            forum_id = int(forum_id_str)
            forum_channel = ctx.guild.get_channel(forum_id)
            forum_text = forum_channel.mention if forum_channel else f"ID: {forum_id} (Not found)"
            
            text += f"**Forum: {forum_text}**\n"
            for ann_id_str, message in announcements.items():
                ann_id = int(ann_id_str)
                ann_channel = ctx.guild.get_channel(ann_id)
                ann_text = ann_channel.mention if ann_channel else f"ID: {ann_id} (Not found)"
                text += f"→ Announcing in: {ann_text}\n"
                text += f"  *Message:* {message}\n"
            text += "\n"

        await ctx.send(text)

    @forumset.command()
    async def message(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel, *, text: str):
        """
        Set the announcement message for a specific forum and channel pair.

        Available placeholders:
        {topic} - The name of the new topic
        {forum} - The name of the forum channel
        {link} - The link to the new topic

        Use \\n for line breaks.
        """
        async with self.config.guild(ctx.guild).forums() as forums:
            if str(forum.id) not in forums or str(channel.id) not in forums[str(forum.id)]:
                await ctx.send(f"No announcement set for {channel.mention} in {forum.mention}. Use `[p]forumset setup` first.")
                return
            
            forums[str(forum.id)][str(channel.id)] = text
        await ctx.send(f"Announcement message updated for {forum.mention} -> {channel.mention}.")

    @forumset.command(name="defaultmessage")
    async def defaultmessage(self, ctx, *, text: str):
        """
        Set the default announcement message for new setups.

        Use \\n for line breaks.
        """
        await self.config.guild(ctx.guild).announcement_message.set(text)
        await ctx.send("Default announcement message updated.")

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread):
        """Triggered when a new thread (forum topic) is created."""
        guild = thread.guild
        if not guild:
            return

        forums = await self.config.guild(guild).forums()
        if not forums:
            return

        forum_id_str = str(thread.parent_id)
        if forum_id_str in forums:
            announcements = forums[forum_id_str]
            forum_channel = thread.parent or guild.get_channel(thread.parent_id)
            forum_name = forum_channel.name if forum_channel else "Unknown Forum"

            for ann_id_str, message_template in announcements.items():
                ann_id = int(ann_id_str)
                announcement_channel = guild.get_channel(ann_id)
                if announcement_channel:
                    try:
                        final_message = message_template.replace("\\n", "\n").format(
                            topic=thread.name,
                            forum=forum_name,
                            link=thread.jump_url
                        )
                    except Exception:
                        # Fallback to default if formatting fails
                        final_message = f"A new topic has been created in the forum: **{thread.name}**\n{thread.jump_url}"
                    
                    try:
                        await announcement_channel.send(final_message)
                    except discord.Forbidden:
                        pass # Could log this or handle it better
