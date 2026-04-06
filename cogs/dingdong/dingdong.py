from redbot.core import commands

class DingDong(commands.Cog):
    """A basic ping/pong cog."""

    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def ding(self, ctx):
        """Reply with Pong!"""
        await ctx.send("Dong!")

    @commands.command()
    async def dong(self, ctx):
        """Reply with Ping!"""
        await ctx.send("Ding!")
