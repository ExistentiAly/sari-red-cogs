from .my_cog import MyCog


async def setup(bot):
    await bot.add_cog(MyCog(bot))
