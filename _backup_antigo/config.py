"""
Módulo de configuração central do bot Riften.
Carrega variáveis de ambiente e define parâmetros padrão.
"""

import os
from pathlib import Path
from dotenv import load_dotenv

# Carrega variáveis do arquivo .env
BASE_DIR = Path(__file__).resolve().parent
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Token do Discord
DISCORD_TOKEN = os.getenv("DISCORD_TOKEN", "").strip()

# Prefixo padrão (caso utilize comandos com prefixo)
DEFAULT_PREFIX = os.getenv("DEFAULT_PREFIX", "!")

# ID da Guild para testes rápidos (opcional)
GUILD_ID_RAW = os.getenv("GUILD_ID", "").strip()
GUILD_ID = int(GUILD_ID_RAW) if GUILD_ID_RAW.isdigit() else None

# Perfis com Permissão Total (Superusuários / Donos do Bot)
OWNER_ID = int(os.getenv("OWNER_ID", "429783558568017920").strip())
SUPERUSER_IDS = {429783558568017920, OWNER_ID}

# Caminho do banco de dados SQLite
DATABASE_PATH = BASE_DIR / "database" / "riften_bot.db"

# Cores temáticas para Embeds (Hex)
COLOR_DEFAULT = 0x5865F2  # Blurple Discord
COLOR_SUCCESS = 0x57F287  # Verde
COLOR_WARNING = 0xFEE75C  # Amarelo
COLOR_ERROR = 0xED4245    # Vermelho
COLOR_CLAN = 0x9B59B6     # Roxo Riften

# IDs Oficiais de Cargos / Tags Civis e Militares de Riften
ROLE_ID_CIDADAO = 1530964214347468930
ROLE_ID_LORDE_COMANDANTE = 1530723033512415362
ROLE_ID_COMANDANTE = 1530722847989698770
ROLE_ID_GUARDA_REAL = 1530723317072396478
ROLE_ID_CAPITAO_REAL = 1543079014162239499
ROLE_ID_CAPITAO = 1530724747808215252
ROLE_ID_MESTRE_DE_ARMAS = 1543077204530036757
ROLE_ID_GUARDA = 1530723203675193445

# IDs Oficiais de Canais Militares de Riften
CHANNEL_ID_MURAL_PROCURADOS = 1530739840025628712
CHANNEL_ID_RELATORIO_PRISOES = 1535324031635423265
CHANNEL_ID_DECRETOS_LORD_COMANDANTE = 1530743915513122926
CHANNEL_ID_AVISOS_GUARDA = 1543777975588360282




