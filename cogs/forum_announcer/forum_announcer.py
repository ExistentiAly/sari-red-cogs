from redbot.core import commands, Config
import discord

class ForumAnnouncer(commands.Cog):
    """Announces new forum topics in a registered text channel."""

    def __init__(self, bot):
        self.bot = bot
        self.config = Config.get_conf(self, identifier=2738491023)
        default_guild = {
            "forum_channel": None,
            "announcement_channel": None
        }
        self.config.register_guild(**default_guild)

    @commands.group()
    @commands.guild_only()
    @commands.admin_or_permissions(manage_guild=True)
    async def forumset(self, ctx):
        """Settings for forum announcer."""
        pass

    @forumset.command()
    async def forum(self, ctx, channel: discord.ForumChannel):
        """Set the forum channel to monitor."""
        await self.config.guild(ctx.guild).forum_channel.set(channel.id)
        await ctx.send(f"Monitoring forum channel: {channel.mention}")

    @forumset.command()
    async def channel(self, ctx, channel: discord.TextChannel):
        """Set the text channel for announcements."""
        await self.config.guild(ctx.guild).announcement_channel.set(channel.id)
        await ctx.send(f"Announcements will be sent to: {channel.mention}")

    @commands.Cog.listener()
    async def on_thread_create(self, thread: discord.Thread):
        """Triggered when a new thread (forum topic) is created."""
        guild = thread.guild
        if not guild:
            return

        forum_id = await self.config.guild(guild).forum_channel()
        announcement_id = await self.config.guild(guild).announcement_channel()

        if forum_id is None or announcement_id is None:
            return

        # Check if the thread's parent is the registered forum channel
        if thread.parent_id == forum_id:
            announcement_channel = guild.get_channel(announcement_id)
            if announcement_channel:
                # Forum topics are essentially threads.
                # When a forum topic is created, on_thread_create is called.
                await announcement_channel.send(
                    f"A new topic has been created in the forum: **{thread.name}**\n{thread.jump_url}"
                )
