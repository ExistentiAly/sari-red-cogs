from redbot.core import commands, Config
import discord

class ForumAnnouncer(commands.Cog):
    """Announces new forum topics in a registered text channel."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=2738491023)
        default_guild = {
            "channel_pairs": {} # forum_id: announcement_id
        }
        self.config.register_guild(**default_guild)
        self.bot.loop.create_task(self._migrate_config())

    async def _migrate_config(self):
        """Migrate old single-channel configuration to the new pair system."""
        all_guilds = await self.config.all_guilds()
        for guild_id, settings in all_guilds.items():
            forum_id = settings.get("forum_channel")
            announcement_id = settings.get("announcement_channel")
            if forum_id and announcement_id:
                async with self.config.guild_from_id(guild_id).channel_pairs() as pairs:
                    if str(forum_id) not in pairs:
                        pairs[str(forum_id)] = announcement_id
                
                # Clear old settings
                await self.config.guild_from_id(guild_id).forum_channel.clear()
                await self.config.guild_from_id(guild_id).announcement_channel.clear()

    @commands.group()
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def forumset(self, ctx):
        """Settings for forum announcer."""
        pass

    @forumset.command(name="setup")
    async def setup(self, ctx, forum: discord.ForumChannel, channel: discord.TextChannel):
        """Set both the forum and announcement channels in one command."""
        guild = ctx.guild
        async with self.config.guild(guild).channel_pairs() as pairs:
            pairs[str(forum.id)] = channel.id
        await ctx.send(f"Setup complete!\nMonitoring: {forum.mention}\nAnnouncing in: {channel.mention}")

    @forumset.command()
    async def remove(self, ctx, forum: discord.ForumChannel):
        """Remove a forum channel from monitoring."""
        guild = ctx.guild
        async with self.config.guild(guild).channel_pairs() as pairs:
            if str(forum.id) in pairs:
                del pairs[str(forum.id)]
                await ctx.send(f"Removed monitoring for: {forum.mention}")
            else:
                await ctx.send(f"Forum {forum.mention} is not being monitored.")

    @forumset.command()
    async def show(self, ctx):
        """Show current configuration for forum announcer."""
        channel_pairs = await self.config.guild(ctx.guild).channel_pairs()
        
        if not channel_pairs:
            await ctx.send("No forum channels are currently being monitored.")
            return

        text = "**Forum Announcer Settings**\n"
        for forum_id_str, announcement_id in channel_pairs.items():
            forum_id = int(forum_id_str)
            forum_channel = ctx.guild.get_channel(forum_id)
            forum_text = forum_channel.mention if forum_channel else f"ID: {forum_id} (Not found)"
            
            announcement_channel = ctx.guild.get_channel(announcement_id)
            announcement_text = announcement_channel.mention if announcement_channel else f"ID: {announcement_id} (Not found)"
            
            text += f"Monitoring: {forum_text} → Announcing in: {announcement_text}\n"

        await ctx.send(text)

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread):
        """Triggered when a new thread (forum topic) is created."""
        guild = thread.guild
        if not guild:
            return

        channel_pairs = await self.config.guild(guild).channel_pairs()
        if not channel_pairs:
            return

        forum_id_str = str(thread.parent_id)
        if forum_id_str in channel_pairs:
            announcement_id = channel_pairs[forum_id_str]
            announcement_channel = guild.get_channel(announcement_id)
            if announcement_channel:
                await announcement_channel.send(
                    f"A new topic has been created in the forum: **{thread.name}**\n{thread.jump_url}"
                )
