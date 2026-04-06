from .dingdong import DingDong

async def setup(bot):
    await bot.add_cog(DingDong(bot))
