from .pingpong import PingPong

async def setup(bot):
    await bot.add_cog(PingPong(bot))
