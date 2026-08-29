"""
Ponto de entrada principal do Bot de Gestão Discord (Riften).
"""

import sys
import asyncio
import logging
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands

from config import DISCORD_TOKEN, DEFAULT_PREFIX, GUILD_ID
from database.db import db
from utils.embeds import base_embed, clan_embed

# Configuração de Logs no Terminal
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S"
)
logger = logging.getLogger("RiftenBot")

# Configuração de Intents do Discord
intents = discord.Intents.default()
intents.message_content = True
intents.members = True
intents.guilds = True


class RiftenBot(commands.Bot):
    def __init__(self):
        super().__init__(
            command_prefix=DEFAULT_PREFIX,
            intents=intents,
            help_command=None
        )

    async def setup_hook(self):
        """Inicializa banco de dados, carrega Cogs, Views persistentes e sincroniza Slash Commands."""
        logger.info("Inicializando banco de dados SQLite...")
        await db.init_db()
        logger.info("Banco de dados SQLite pronto!")

        # 1. Carregamento dos Cogs (Módulos)
        cogs_dir = Path(__file__).parent / "cogs"
        for cog_file in cogs_dir.glob("*.py"):
            if cog_file.name.startswith("__"):
                continue
            cog_name = f"cogs.{cog_file.stem}"
            try:
                await self.load_extension(cog_name)
                logger.info(f"Módulo carregado com sucesso: {cog_name}")
            except Exception as e:
                logger.error(f"Falha ao carregar módulo {cog_name}: {e}", exc_info=True)

        # 2. Registro de Views Persistentes (sobrevivem a reinicializações)
        from cogs.tickets import TicketLaunchView, TicketControlView
        from cogs.clan_rpg import EventAttendanceView
        from cogs.welcome import WelcomeClassView, GuardApprovalView
        from cogs.professions import ProfessionsPanelView
        from cogs.financial import FinancialPanelView
        from cogs.shops import RealEstateCatalogView, ShopManagementView
        self.add_view(TicketLaunchView())
        self.add_view(TicketControlView())
        self.add_view(EventAttendanceView())
        self.add_view(WelcomeClassView())
        self.add_view(GuardApprovalView())
        self.add_view(ProfessionsPanelView())
        self.add_view(FinancialPanelView())
        self.add_view(RealEstateCatalogView())
        self.add_view(ShopManagementView())
        logger.info("Views persistentes registradas com sucesso.")

        # 3. Sincronização dos Slash Commands
        try:
            if GUILD_ID:
                guild_obj = discord.Object(id=GUILD_ID)
                self.tree.copy_global_to(guild=guild_obj)
                synced = await self.tree.sync(guild=guild_obj)
                logger.info(f"Sincronizados {len(synced)} Slash Commands na Guild de teste ID: {GUILD_ID}")
            else:
                synced = await self.tree.sync()
                logger.info(f"Sincronizados {len(synced)} Slash Commands globalmente no Discord!")
        except Exception as e:
            logger.error(f"Erro ao sincronizar Slash Commands: {e}")

    async def on_ready(self):
        """Disparado quando o bot está 100% conectado e pronto."""
        logger.info(f"==================================================")
        logger.info(f"  BOT ONLINE: {self.user.name}#{self.user.discriminator} (ID: {self.user.id})")
        logger.info(f"  Servidores conectados: {len(self.guilds)}")
        logger.info(f"  discord.py versão: {discord.__version__}")
        logger.info(f"==================================================")

        # Define status de atividade
        activity = discord.Activity(
            type=discord.ActivityType.watching,
            name="Gestão & RPG | /ajuda"
        )
        await self.change_presence(status=discord.Status.online, activity=activity)


bot = RiftenBot()


@bot.tree.command(name="ajuda", description="Exibe a lista de comandos e guia de uso do bot Riften.")
async def ajuda(interaction: discord.Interaction):
    """Comando geral de ajuda com todos os recursos explicados."""
    embed = clan_embed(
        "🛡️ Central de Ajuda & Guia - Riften Bot",
        "Bem-vindo ao sistema de gestão! Aqui estão os comandos disponíveis categorizados por módulo:"
    )

    embed.add_field(
        name="🏪 Comércios, Imóveis & Trabalhadores Reais",
        value=(
            "• `/painel_imoveis` — Catálogo público com lojas e imóveis à venda.\n"
            "• `/loja_comprar [id]` — Adquire um estabelecimento anunciado à venda.\n"
            "• `/painel_loja [id]` — Painel do proprietário com saldo, funcionários e atalhos.\n"
            "• `/loja_vender [id] [preco]` — Anuncia sua loja no mercado imobiliário.\n"
            "• `/loja_contratar [id] [membro] [cargo] [salario]` — Contrata trabalhador real.\n"
            "• `/loja_demitir [id] [membro]` — Encerra o contrato de um funcionário.\n"
            "• `/loja_pagar_funcionario [id] [membro] [valor]` — Paga soldo pelo caixa da loja.\n"
            "• `/loja_pagar_folha [id]` — Paga todos os funcionários ativos da loja de uma vez.\n"
            "• `/loja_bater_ponto [id] [atividade] [relatorio]` — Trabalhador registra turno.\n"
            "• `/meus_empregos` — Consulta carteira de trabalho e ganhos acumulados.\n"
            "• `/loja_trabalhadores [id]` — Lista a equipe de funcionários da loja.\n"
            "• `/loja_criar [nome] [categoria] [preco]` — *(Admin)* Funda novo comércio."
        ),
        inline=False
    )

    embed.add_field(
        name="🏛️ Gestão Financeira & Tesouraria Real",
        value=(
            "• `/painel_financeiro` — Publica o Painel Geral com saldo, cofre e botões interativos.\n"
            "• `/tesouro_depositar [valor] [motivo]` — Registra entrada de moedas no Cofre.\n"
            "• `/tesouro_sacar [valor] [motivo]` — Registra despesa/saque no Cofre Real.\n"
            "• `/pagar_guarda [guarda] [valor] [motivo]` — Emite recibo e pagamento de soldo.\n"
            "• `/pagar_folha_guarda [valor] [motivo]` — Paga o soldo em lote para toda a Guarda.\n"
            "• `/extrato_guarda [membro]` — Exibe o histórico de soldos recebidos pelo guarda.\n"
            "• `/folha_historico` — Relatório geral dos lançamentos da Capitania."
        ),
        inline=False
    )

    embed.add_field(
        name="⚒️ Ofícios & Profissões (Coleta & Artesanato)",
        value=(
            "• `/criar_cargos_profissoes` — Cria automaticamente todos os cargos no servidor.\n"
            "• `/painel_profissoes` — Publica o painel de seleção de Coleta & Artesanato.\n"
            "• `/minhas_profissoes` — Exibe as profissões ativas do seu personagem."
        ),
        inline=False
    )

    embed.add_field(
        name="🏰 Gestão de Clã & RPG",
        value=(
            "• `/cla_perfil [membro]` — Exibe ficha, patente, presenças e profissões.\n"
            "• `/cla_membros` — Lista todos os membros e suas patentes.\n"
            "• `/cla_registrar` — Cadastra um novo membro na hierarquia.\n"
            "• `/cla_promover` — Promove um membro para patente superior.\n"
            "• `/cla_rebaixar` — Rebaixa a patente de um membro.\n"
            "• `/evento_criar` — Cria missão/evento com botões de presença interativos.\n"
            "• `/evento_fechar` — Finaliza o evento e computa as presenças."
        ),
        inline=False
    )

    embed.add_field(
        name="📩 Sistema de Tickets & Suporte",
        value=(
            "• `/painel_ticket` — Publica o painel de atendimento com botão no canal.\n"
            "• *Botões no Ticket:* `🔒 Fechar`, `🙋 Assumir Atendimento`, `🗑️ Deletar`."
        ),
        inline=False
    )

    embed.add_field(
        name="🎭 Gestão de Cargos & Boas-Vindas",
        value=(
            "• `/painel_boasvindas` — Publica painel com botões de Cidadão, Comerciante e Alistamento.\n"
            "• `/registrar [membro] [nick] [classe]` — Registra manualmente um membro.\n"
            "• `/painel_cargos` — Cria painel de botões para membros escolherem cargos.\n"
            "• `/cargo_dar` & `/cargo_remover` — Atribui ou remove cargos de membros."
        ),
        inline=False
    )

    embed.add_field(
        name="⚙️ Configurações Administrativas",
        value=(
            "• `/config_ver` — Visualiza todas as configurações ativas.\n"
            "• `/config_classes` — Define os cargos das classes Cidadão, Comerciante e Guarda.\n"
            "• `/config_guarda` — Define o cargo de Capitão e o canal do quartel/alistamento.\n"
            "• `/config_boasvindas` — Define canal de entrada e auto-role.\n"
            "• `/config_tickets` — Define categoria e cargo de suporte.\n"
            "• `/config_logs` — Define canal de auditoria do servidor."
        ),
        inline=False
    )

    await interaction.response.send_message(embed=embed, ephemeral=True)


def main():
    if not DISCORD_TOKEN or DISCORD_TOKEN == "SEU_TOKEN_AQUI":
        print("\n" + "=" * 65)
        print("❌ ERRO: DISCORD_TOKEN NÃO CONFIGURADO!")
        print("Por favor, abra o arquivo .env e cole o Token do seu bot.")
        print("Obtenha o token em: https://discord.com/developers/applications")
        print("=" * 65 + "\n")
        return

    try:
        bot.run(DISCORD_TOKEN)
    except discord.LoginFailure:
        print("\n❌ ERRO: O Token fornecido no arquivo .env é inválido!\n")
    except Exception as e:
        print(f"\n❌ ERRO ao iniciar o bot: {e}\n")


if __name__ == "__main__":
    main()
