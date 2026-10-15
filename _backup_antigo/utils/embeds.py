"""
Gerador padronizado de Embeds para o bot Riften.
"""

from datetime import datetime, timezone
import discord
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_ERROR, COLOR_CLAN


def base_embed(title: str, description: str = "", color: int = COLOR_DEFAULT) -> discord.Embed:
    """Cria um Embed base estilizado com timestamp e rodapé padrão."""
    embed = discord.Embed(
        title=title,
        description=description,
        color=color,
        timestamp=datetime.now(timezone.utc)
    )
    embed.set_footer(text="Riften Management Bot • Sistema de Gestão")
    return embed


def success_embed(title: str, description: str = "") -> discord.Embed:
    """Retorna um embed de sucesso (verde)."""
    return base_embed(f"✅ {title}", description, COLOR_SUCCESS)


def error_embed(title: str, description: str = "") -> discord.Embed:
    """Retorna um embed de erro (vermelho)."""
    return base_embed(f"❌ {title}", description, COLOR_ERROR)


def warning_embed(title: str, description: str = "") -> discord.Embed:
    """Retorna um embed de aviso (amarelo)."""
    return base_embed(f"⚠️ {title}", description, COLOR_WARNING)


def clan_embed(title: str, description: str = "") -> discord.Embed:
    """Retorna um embed temático para o clã/RPG (roxo)."""
    return base_embed(f"🛡️ {title}", description, COLOR_CLAN)
