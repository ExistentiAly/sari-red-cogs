from .forum_announcer import ForumAnnouncer

async def setup(bot):
    await bot.add_cog(ForumAnnouncer(bot))
