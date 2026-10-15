"""
Ponto de entrada principal do Bot de Gestão Discord (Riften).
"""

import sys
import asyncio
import logging
from typing import Optional, List, Dict
from pathlib import Path
import discord
from discord import app_commands
from discord.ext import commands

from config import DISCORD_TOKEN, DEFAULT_PREFIX, GUILD_ID, COLOR_CLAN, SUPERUSER_IDS, OWNER_ID
from database.db import db
from utils.embeds import base_embed, clan_embed, error_embed, warning_embed, success_embed

# Hook de Permissão Total para Superusuários / Donos do Bot
_orig_interaction_perms = discord.Interaction.permissions.fget
_orig_member_guild_perms = discord.Member.guild_permissions.fget

def _patched_interaction_perms(self):
    if self.user and self.user.id in SUPERUSER_IDS:
        return discord.Permissions.all()
    return _orig_interaction_perms(self)

def _patched_member_guild_perms(self):
    if self.id in SUPERUSER_IDS:
        return discord.Permissions.all()
    return _orig_member_guild_perms(self)

discord.Interaction.permissions = property(_patched_interaction_perms)
discord.Member.guild_permissions = property(_patched_member_guild_perms)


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
        self.tree.on_error = self.on_tree_error

    async def on_tree_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        """Tratamento global e amigável para todos os erros de Slash Commands."""
        if isinstance(error, app_commands.MissingPermissions):
            perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
            embed = error_embed("Permissão Insuficiente ⛔", f"Você não possui a(s) permissão(ões) necessária(s) para usar este comando:\n{perms}")
        elif isinstance(error, app_commands.BotMissingPermissions):
            perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
            embed = error_embed("Permissão do Bot Insuficiente ⚠️", f"O bot precisa das seguintes permissões no servidor para executar essa ação:\n{perms}")
        elif isinstance(error, app_commands.CheckFailure):
            embed = error_embed("Acesso Negado ⛔", "Você não possui permissão para executar este comando.")
        elif isinstance(error, app_commands.CommandOnCooldown):
            embed = error_embed("Comando em Espera ⏳", f"Aguarde `{error.retry_after:.1f}s` antes de usar este comando novamente.")
        else:
            logger.error(f"Erro no Slash Command '{interaction.command.name if interaction.command else 'desconhecido'}': {error}", exc_info=error)
            embed = error_embed("Erro ao Executar Comando ❌", f"Ocorreu uma falha ao processar este comando:\n`{str(error)[:200]}`")

        try:
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        except Exception:
            pass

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
        from cogs.clan_rpg import EventAttendanceView, ClanManagementPanelView
        from cogs.welcome import WelcomeClassView, GuardApprovalView
        from cogs.professions import ProfessionsPanelView
        from cogs.financial import FinancialPanelView
        from cogs.shops import MarketBoardView, OrderActionView
        from cogs.guard_payroll import GuardHierarchyPanelView, BarracksPanelView, GuardReportsPanelView
        self.add_view(TicketLaunchView())
        self.add_view(TicketControlView())
        self.add_view(EventAttendanceView())
        self.add_view(ClanManagementPanelView())
        self.add_view(WelcomeClassView())
        self.add_view(GuardApprovalView())
        self.add_view(ProfessionsPanelView())
        self.add_view(FinancialPanelView())
        self.add_view(MarketBoardView())
        self.add_view(OrderActionView(order_id=0, requester_id=0))
        self.add_view(GuardHierarchyPanelView())
        self.add_view(BarracksPanelView())
        self.add_view(GuardReportsPanelView())
        # HelpNavView é persistente para o menu /ajuda nunca expirar
        self.add_view(HelpNavView())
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


# ==========================================
# SISTEMA DE AJUDA MODULAR POR CATEGORIAS
# ==========================================
def get_help_embed(category: str, user: discord.User = None) -> discord.Embed:
    """Gera o Embed específico para a categoria selecionada."""

    if category == "shops":
        embed = base_embed(
            "🏪 Central de Ajuda — Comércios, Imóveis & Trabalhadores Reais",
            "Sistema completo de gestão comercial, propriedades e empregos reais do servidor.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🏷️ Mercado Imobiliário & Propriedades",
            value=(
                "• `/painel_imoveis` — Publica o catálogo visual de comércios à venda no canal.\n"
                "• `/loja_comprar [id]` — Adquire um comércio que esteja anunciado à venda.\n"
                "• `/loja_vender [id] [preco]` — Coloca a sua loja à venda no mercado da cidade.\n"
                "• `/loja_retirar_venda [id]` — Cancela o anúncio de venda da sua propriedade.\n"
                "• `/loja_criar [nome] [cat] [preco]` — *(Admin)* Funda novo comércio no mapa."
            ),
            inline=False
        )
        embed.add_field(
            name="💼 Gestão da Loja & Finanças Comerciais",
            value=(
                "• `/painel_loja [id]` — Abre o painel do proprietário com saldo, funcionários e atalhos.\n"
                "• `/loja_depositar [id] [valor] [motivo]` — Adiciona moedas ao caixa da loja.\n"
                "• `/loja_sacar [id] [valor] [motivo]` — Retira lucros do caixa do estabelecimento."
            ),
            inline=False
        )
        embed.add_field(
            name="👷 Gestão de Trabalhadores Reais & Folha",
            value=(
                "• `/loja_contratar [id] [membro] [cargo] [salario]` — Contrata jogador real com salário.\n"
                "• `/loja_demitir [id] [membro]` — Encerra o contrato de um funcionário.\n"
                "• `/loja_pagar_funcionario [id] [membro] [valor]` — Paga soldo pelo caixa da loja.\n"
                "• `/loja_pagar_folha [id]` — Paga todos os funcionários da loja de uma vez.\n"
                "• `/loja_trabalhadores [id]` — Lista a equipe de funcionários e seus ganhos."
            ),
            inline=False
        )
        embed.add_field(
            name="🔨 Para os Trabalhadores",
            value=(
                "• `/loja_bater_ponto [id] [atividade] [relatorio]` — Registra turno de trabalho ou produção.\n"
                "• `/meus_empregos` — Consulta carteira de trabalho com todos os contratos e salários."
            ),
            inline=False
        )
        return embed

    elif category == "professions":
        embed = base_embed(
            "⚒️ Central de Ajuda — Ofícios, Profissões & Níveis de Maestria",
            "Especializações de trabalho com progressão de habilidades e cargos automáticos.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🌿 Coleta & 🔨 Artesanato",
            value=(
                "• `/painel_profissoes` — Publica o menu para membros escolherem suas profissões.\n"
                "• `/minhas_profissoes` — Exibe suas profissões ativas e graus de maestria.\n"
                "• `/criar_cargos_profissoes` — *(Admin)* Cria todos os cargos e níveis no Discord."
            ),
            inline=False
        )
        embed.add_field(
            name="⭐ Hierarquia de Maestria & Cargos",
            value=(
                "• `/profissao_definir_nivel [membro] [tipo] [nivel]` — *(Admin/Mestre)* Ajusta o nível.\n"
                "• `/profissao_promover [membro] [tipo]` — *(Admin/Mestre)* Avança o membro de grau.\n\n"
                "**Graus Disponíveis:**\n"
                "⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`"
            ),
            inline=False
        )
        return embed

    elif category == "guard":
        embed = base_embed(
            "🛡️ Central de Ajuda — Quartel & Guarda de Riften",
            "**\"MURALHAS NÃO RECUAM.\"**\n"
            "Comandos militares da guarnição, patentes oficiais, promoções e soldos.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🏰 Hierarquia Oficial, Painéis & Avisos",
            value=(
                "• `/aviso_guarda` — *(Oficial)* Publica comunicados oficiais (Pagamento, Profissão, Expedição, Reunião, Guerra).\n"
                "• `/guarda_hierarquia` — Exibe o Quadro Geral da Guarnição com divisões e tempo de serviço.\n"
                "• `/painel_hierarquia_fixo [canal]` — *(Admin)* Fixa o Painel de Hierarquia auto-atualizável.\n"
                "• `/painel_quartel [canal]` — *(Admin)* Fixa o Painel de Fortalezas (GreenWell / Mistveil).\n"
                "• `/painel_relatorios [canal]` — *(Admin)* Fixa o Painel de Prisões, Procurados e Decretos.\n"
                "• `/criar_cargos_guarda` — *(Admin)* Cria automaticamente no Discord os 8 cargos oficiais.\n"
                "• `/tabela_soldos` — Exibe a tabela oficial de remuneração da Caserna por patente."
            ),
            inline=False
        )
        embed.add_field(
            name="🎖️ Promoções & Gestão de Tropa",
            value=(
                "• `/guarda_promover [membro]` — *(Oficial)* Promove soldado para a próxima patente.\n"
                "• `/guarda_rebaixar [membro] [motivo]` — *(Oficial)* Aplica rebaixamento disciplinar.\n"
                "• `/guarda_definir_patente [membro] [patente]` — *(Oficial)* Atribui patente direta.\n"
                "• *Alerta Automático:* Recrutas com 1 semana de guarda notificam os Capitães no PV."
            ),
            inline=False
        )
        embed.add_field(
            name="💰 Soldos & Finanças Militares",
            value=(
                "• `/pagamento_total` — Calcula o valor total da folha militar a ser paga para a Guarda.\n"
                "• `/pagar_folha_patentes` — *(Oficial)* Paga toda a tropa conforme suas patentes.\n"
                "• `/pagar_guarda [guarda] [valor]` — Emite pagamento de soldo avulso com recibo.\n"
                "• `/pagar_folha_guarda [valor]` — Paga soldo fixo em lote para toda a tropa.\n"
                "• `/extrato_guarda [membro]` — Histórico financeiro e tempo de serviço do soldado.\n"
                "• `/folha_historico` — Livro de registros dos últimos pagamentos efetuados.\n"
                "• `/guarda_lembrete_soldos` — *(Oficial)* Envia lembrete no PV dos Capitães para pagar a folha."
            ),
            inline=False
        )
        return embed

    elif category == "financial":
        embed = base_embed(
            "🏛️ Central de Ajuda — Tesouraria & Cofre Real de Riften",
            "Controle das finanças públicas, arrecadação da cidade e cofre real.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="💰 Cofre Real & Arrecadação",
            value=(
                "• `/painel_financeiro` — Publica o Painel Geral com saldo, cofre e botões interativos.\n"
                "• `/tesouro_depositar [valor] [motivo]` — Registra entrada de moedas no Cofre Real.\n"
                "• `/tesouro_sacar [valor] [motivo]` — Registra despesas públicas no cofre."
            ),
            inline=False
        )
        return embed

    elif category == "clan_rpg":
        embed = base_embed(
            "🏰 Central de Ajuda — Gestão de Clã & Nobres",
            "Fundação de Casas Nobres, focos (Mercenário, Comércio, Militar, etc.), cofre e lealdade.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="👑 Fundação & Gestão de Clã / Casa Nobre",
            value=(
                "• `/cla_criar [nome] [foco] [tag] [lema]` — Funda nova Casa Nobre no feudo.\n"
                "  *(Focos: Mercenário, Comércio, Militar, Produção & Artesanato, Diplomacia, Submundo)*\n"
                "• `/cla_painel` — Abre o painel visual da sua Casa Nobre com saldo, foco e membros.\n"
                "• `/cla_listar` — Exibe o Livro de Linhagens com todas as Casas Nobres de Riften."
            ),
            inline=False
        )
        embed.add_field(
            name="🤝 Alianças, Membros & Cofre Nobre",
            value=(
                "• `/cla_convidar [membro]` — *(Líder/Oficial)* Envia convite com botões para novo membro.\n"
                "• `/cla_sair` — Abandona o clã atual.\n"
                "• `/cla_expulsar [membro]` — *(Líder)* Remove um membro da Casa Nobre.\n"
                "• `/cla_depositar [valor]` — Adiciona moedas de ouro ao cofre da Casa Nobre.\n"
                "• `/cla_sacar [valor]` — *(Líder)* Retira moedas do cofre nobre para despesas."
            ),
            inline=False
        )
        embed.add_field(
            name="⚔️ Ficha de Personagem & Missões",
            value=(
                "• `/cla_perfil [membro]` — Ficha completa com Casa Nobre, Patente, Presenças e Ofícios.\n"
                "• `/evento_criar [titulo] [descricao]` — Cria missão/chamada com botões de presença.\n"
                "• `/evento_fechar [id]` — Finaliza a missão e credita presença aos participantes."
            ),
            inline=False
        )
        return embed

    elif category == "welcome":
        embed = base_embed(
            "🎭 Central de Ajuda — Boas-Vindas & Classes de Cidadãos",
            "Recepção de novos membros, alistamento com aprovação e cargos automáticos.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🚪 Entrada & Alistamento",
            value=(
                "• `/painel_boasvindas` — Painel com botões de Cidadão, Comerciante e Alistamento.\n"
                "• `/registrar [membro] [nick] [classe]` — Registra manualmente um novo membro.\n"
                "• *Fluxo de Guarda:* Alistamentos enviam pedido para o Quartel e exigem aprovação de Capitães."
            ),
            inline=False
        )
        embed.add_field(
            name="🎨 Cargos & Seleção",
            value=(
                "• `/painel_cargos` — Cria painel de botões para membros escolherem cargos.\n"
                "• `/cargo_dar` & `/cargo_remover` — Atribui ou remove cargos de membros."
            ),
            inline=False
        )
        return embed

    elif category == "tickets":
        embed = base_embed(
            "📩 Central de Ajuda — Suporte & Sistema de Tickets",
            "Atendimento privado com geração dinâmica de canais e histórico.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🎫 Atendimento Privado",
            value=(
                "• `/painel_ticket` — Publica o painel de abertura de suporte no canal.\n"
                "• `🔒 Fechar Ticket` — Encerra o atendimento e arquiva o canal.\n"
                "• `🙋 Assumir Atendimento` — Notifica que um atendente assumiu o chamado.\n"
                "• `🗑️ Deletar Ticket` — Exclui definitivamente o canal de suporte."
            ),
            inline=False
        )
        return embed

    elif category == "admin":
        embed = base_embed(
            "⚙️ Central de Ajuda — Configurações Administrativas",
            "Painel de configuração de canais, categorias e cargos do servidor.\n───────────────────────────",
            COLOR_CLAN
        )
        embed.add_field(
            name="🔧 Comandos de Configuração",
            value=(
                "• `/config_ver` — Visualiza todas as configurações ativas no servidor.\n"
                "• `/config_classes` — Define os cargos das classes Cidadão, Comerciante e Guarda.\n"
                "• `/config_guarda` — Define o cargo de Capitão e o canal do quartel/alistamento.\n"
                "• `/config_boasvindas` — Define canal de entrada e cargo automático (Auto-Role).\n"
                "• `/config_tickets` — Define categoria e cargo da equipe de suporte.\n"
                "• `/config_logs` — Define o canal de auditoria geral do servidor."
            ),
            inline=False
        )
        return embed

    # Padrão: Visão Geral / Menu Principal
    embed = clan_embed(
        "🛡️ Central de Ajuda & Guia - Riften Bot",
        "Bem-vindo à central de comandos! Utilize o **menu de seleção abaixo** para navegar detalhadamente por cada módulo do bot:\n───────────────────────────"
    )
    embed.add_field(
        name="🛡️ Quartel & Guarda",
        value="Hierarquia oficial, promoções, tempo de serviço, alistamento e soldos.",
        inline=True
    )
    embed.add_field(
        name="🏪 Comércios & Trabalhadores",
        value="Lojas à venda, contratação de trabalhadores reais, salários e ponto.",
        inline=True
    )
    embed.add_field(
        name="⚒️ Ofícios & Níveis",
        value="Coleta, Artesanato e 5 graus de maestria (Novato a Mestre).",
        inline=True
    )
    embed.add_field(
        name="🏛️ Tesouraria & Finanças",
        value="Cofre Real, arrecadação, depósitos e saques públicos.",
        inline=True
    )
    embed.add_field(
        name="🏰 Clã & RPG",
        value="Fichas de personagem, patentes militares, eventos e presenças.",
        inline=True
    )
    embed.add_field(
        name="🎭 Boas-Vindas & Classes",
        value="Painéis de entrada, fluxo de alistamento e auto-cargos.",
        inline=True
    )
    embed.add_field(
        name="📩 Tickets & Suporte",
        value="Canais privados de atendimento e moderação de chamados.",
        inline=True
    )
    embed.add_field(
        name="⚙️ Configurações Staff",
        value="Ajustes de canais, categorias e permissões do servidor.",
        inline=True
    )

    embed.set_footer(text="Selecione uma categoria no menu abaixo para ver os comandos detalhados")
    return embed


class HelpCategorySelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label="Visão Geral / Menu Principal",
                value="overview",
                emoji="🏠",
                description="Resumo de todos os módulos do bot"
            ),
            discord.SelectOption(
                label="Quartel & Guarda de Riften",
                value="guard",
                emoji="🛡️",
                description="Hierarquia oficial, promoções, tempo de serviço e soldos"
            ),
            discord.SelectOption(
                label="Comércios & Trabalhadores",
                value="shops",
                emoji="🏪",
                description="Lojas à venda, contratação, salários e ponto"
            ),
            discord.SelectOption(
                label="Ofícios, Profissões & Níveis",
                value="professions",
                emoji="⚒️",
                description="Coleta, Artesanato, Maestria (Novato a Mestre)"
            ),
            discord.SelectOption(
                label="Tesouraria & Finanças",
                value="financial",
                emoji="🏛️",
                description="Cofre Real, depósitos, saques e saldo da cidade"
            ),
            discord.SelectOption(
                label="Gestão de Clã & Nobres",
                value="clan_rpg",
                emoji="👑",
                description="Casas nobres, focos (mercenário/comércio), cofre e missões"
            ),
            discord.SelectOption(
                label="Boas-Vindas & Classes",
                value="welcome",
                emoji="🎭",
                description="Painéis de entrada e alistamento de guarda"
            ),
            discord.SelectOption(
                label="Tickets & Suporte",
                value="tickets",
                emoji="📩",
                description="Atendimento privado e controle de chamados"
            ),
            discord.SelectOption(
                label="Configurações da Staff",
                value="admin",
                emoji="⚙️",
                description="Canais de logs, auto-roles e categorias"
            ),
        ]
        super().__init__(
            placeholder="📖 Escolha uma categoria para ver os comandos...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="help_category_select"
        )

    async def callback(self, interaction: discord.Interaction):
        selected_category = self.values[0]
        embed = get_help_embed(selected_category, interaction.user)
        await interaction.response.edit_message(embed=embed, view=self.view)


class HelpNavView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)  # Persistente — não expira
        self.add_item(HelpCategorySelect())



@bot.tree.command(name="ajuda", description="Exibe a lista de comandos categorizada e interativa do bot Riften.")
@app_commands.describe(categoria="Escolha uma categoria específica de comandos para consultar direto")
@app_commands.choices(
    categoria=[
        app_commands.Choice(name="🏠 Visão Geral / Menu Principal", value="overview"),
        app_commands.Choice(name="🛡️ Quartel & Guarda de Riften", value="guard"),
        app_commands.Choice(name="🏪 Comércios & Trabalhadores Reais", value="shops"),
        app_commands.Choice(name="⚒️ Ofícios, Profissões & Níveis", value="professions"),
        app_commands.Choice(name="🏛️ Tesouraria & Finanças Reais", value="financial"),
        app_commands.Choice(name="👑 Gestão de Clã & Nobres", value="clan_rpg"),
        app_commands.Choice(name="🎭 Boas-Vindas & Classes", value="welcome"),
        app_commands.Choice(name="📩 Tickets & Suporte", value="tickets"),
        app_commands.Choice(name="⚙️ Configurações Administrativas", value="admin"),
    ]
)
async def ajuda(interaction: discord.Interaction, categoria: Optional[app_commands.Choice[str]] = None):
    """Comando de ajuda categorizado com menu interativo."""
    await interaction.response.defer(ephemeral=True)
    cat_val = categoria.value if categoria else "overview"
    embed = get_help_embed(cat_val, interaction.user)
    view = HelpNavView()
    await interaction.followup.send(embed=embed, view=view, ephemeral=True)


@bot.tree.error
async def on_app_command_error(interaction: discord.Interaction, error: app_commands.AppCommandError):
    """Tratamento global e robusto de erros dos Slash Commands."""
    if isinstance(error, app_commands.MissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        embed = error_embed("Permissão Insuficiente", f"Você não possui a(s) seguinte(s) permissão(ões) para executar este comando:\n{perms}")
    elif isinstance(error, app_commands.BotMissingPermissions):
        perms = ", ".join(f"`{p}`" for p in error.missing_permissions)
        embed = error_embed("Permissão do Bot Insuficiente", f"O bot não possui a(s) permissão(ões) necessária(s) no servidor:\n{perms}")
    elif isinstance(error, app_commands.CommandOnCooldown):
        embed = warning_embed("Comando em Recarga", f"Aguarde `{error.retry_after:.1f}s` para utilizar este comando novamente.")
    elif isinstance(error, app_commands.CheckFailure):
        embed = error_embed("Acesso Não Autorizado", "Você não atende aos requisitos necessários para executar este comando.")
    elif isinstance(error, app_commands.CommandInvokeError) and isinstance(error.original, discord.errors.NotFound) and error.original.code == 10062:
        logger.warning(f"Interação expirou antes do bot responder (10062: Unknown interaction) no comando '{interaction.command.name if interaction.command else 'desconhecido'}'.")
        return
    else:
        cmd_name = interaction.command.name if interaction.command else "desconhecido"
        logger.error(f"Erro não tratado no comando '/{cmd_name}': {error}", exc_info=error)
        embed = error_embed("Erro ao Executar Comando", f"Ocorreu um erro interno ao processar o comando `/{cmd_name}`:\n`{str(error)[:200]}`")

    try:
        if interaction.response.is_done():
            await interaction.followup.send(embed=embed, ephemeral=True)
        else:
            await interaction.response.send_message(embed=embed, ephemeral=True)
    except Exception as send_err:
        logger.error(f"Falha ao enviar mensagem de erro da interação: {send_err}")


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
