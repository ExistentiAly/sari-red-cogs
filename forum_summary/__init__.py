from .forum_summary import ForumSummary

async def setup(bot):
    await bot.add_cog(ForumSummary(bot))
