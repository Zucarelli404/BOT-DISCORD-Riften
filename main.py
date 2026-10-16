"""Bot Windhelm (recriado do zero) - apenas o sistema de ENTRADA."""

import os
import logging
import discord
from discord.ext import commands
from dotenv import load_dotenv

load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN", "").strip()
GUILD_ID = os.getenv("GUILD_ID", "").strip()

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("WindhelmBot")

intents = discord.Intents.default()
intents.members = True  # necessário para on_member_join (ativar no Developer Portal)
intents.message_content = True  # necessário para ler o texto dos Decretos e Leis (ativar no Developer Portal)


class WindhelmBot(commands.Bot):
    def __init__(self):
        super().__init__(command_prefix="!", intents=intents, help_command=None)

    async def setup_hook(self):
        await self.load_extension("entrada")
        if GUILD_ID.isdigit():
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            synced = await self.tree.sync(guild=guild)
            # Remove comandos globais antigos (do bot Riften) que ainda estão registrados no Discord
            self.tree.clear_commands(guild=None)
            await self.tree.sync()
        else:
            synced = await self.tree.sync()
        log.info("Slash commands sincronizados: %d", len(synced))

    async def on_ready(self):
        log.info("BOT ONLINE: %s (ID: %s)", self.user, self.user.id)


def main():
    if not TOKEN or TOKEN == "SEU_TOKEN_AQUI":
        print("ERRO: configure DISCORD_TOKEN no arquivo .env")
        return
    WindhelmBot().run(TOKEN)


if __name__ == "__main__":
    main()
