from redbot.core import commands

class PingPong(commands.Cog):
    """A basic ping/pong cog."""

    def __init__(self, bot):
        self.bot = bot

    @commands.command()
    async def ping(self, ctx):
        """Reply with Pong!"""
        await ctx.send("Pong!")

    @commands.command()
    async def pong(self, ctx):
        """Reply with Ping!"""
        await ctx.send("Ping!")
