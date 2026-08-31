"""
Cog de Gestão Militar Oficial da Guarda de Riften.
Hierarquia Oficial conforme o Decreto do Lorde Comandante Varek Blackthrone:
I. ALTO COMANDO: Lorde Comandante
II. COMANDANTES DE DIVISÃO: Comandante, Comandante da Guarda Real
III. CORPO DE OFICIAIS: Alto-Capitão, Capitão, Mestre de Armas
IV. TROPA & RECRUTAMENTO: Guarda, Recruta

Inclui painel fixo de canal com atualização automática periódica a cada 2 minutos.
"""

import discord
from discord import app_commands
from discord.ext import commands, tasks
from typing import Optional, List, Dict, Tuple
from datetime import datetime, timezone
import zoneinfo
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import (
    COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_CLAN,
    ROLE_ID_GUARDA, ROLE_ID_CAPITAO, ROLE_ID_CAPITAO_REAL, ROLE_ID_GUARDA_REAL,
    ROLE_ID_LORDE_COMANDANTE, ROLE_ID_COMANDANTE, ROLE_ID_MESTRE_DE_ARMAS,
    CHANNEL_ID_MURAL_PROCURADOS, CHANNEL_ID_RELATORIO_PRISOES, CHANNEL_ID_DECRETOS_LORD_COMANDANTE
)


# ==============================================================================
# CONSTANTES DAS FORTALEZAS DE RIFTEN
# ==============================================================================
FORTRESS_GREENWELL = "Fortaleza GreenWell"
FORTRESS_MISTVEIL = "Fortaleza Mistveil"

FORTRESS_COLORS = {
    FORTRESS_GREENWELL: discord.Color.from_rgb(39, 174, 96),   # Verde Floresta / Esmeralda
    FORTRESS_MISTVEIL: discord.Color.from_rgb(142, 68, 173),   # Roxo Névoa Real
}

FORTRESS_EMOJIS = {
    FORTRESS_GREENWELL: "🌲",
    FORTRESS_MISTVEIL: "🌫️",
}


async def get_or_create_fortress_roles(guild: discord.Guild) -> Tuple[Optional[discord.Role], Optional[discord.Role]]:
    """Busca ou cria os cargos oficiais de 'Fortaleza GreenWell' e 'Fortaleza Mistveil' no Discord."""
    role_gw = discord.utils.get(guild.roles, name=FORTRESS_GREENWELL)
    if not role_gw:
        try:
            role_gw = await guild.create_role(
                name=FORTRESS_GREENWELL,
                color=FORTRESS_COLORS[FORTRESS_GREENWELL],
                hoist=True,
                mentionable=True,
                reason="Criação automática da Guarnição Fortaleza GreenWell"
            )
        except discord.Forbidden:
            pass

    role_mv = discord.utils.get(guild.roles, name=FORTRESS_MISTVEIL)
    if not role_mv:
        try:
            role_mv = await guild.create_role(
                name=FORTRESS_MISTVEIL,
                color=FORTRESS_COLORS[FORTRESS_MISTVEIL],
                hoist=True,
                mentionable=True,
                reason="Criação automática da Guarnição Fortaleza Mistveil"
            )
        except discord.Forbidden:
            pass

    return role_gw, role_mv


# ==============================================================================
# HIERARQUIA OFICIAL DA GUARDA DE RIFTEN (ORDEM DO ALTO COMANDO)
# ==============================================================================
GUARD_RANKS = [
    # IV. TROPA & RECRUTAMENTO
    {
        "name": "Recruta",
        "division": "IV. Tropa & Recrutamento",
        "emoji": "🗡️",
        "tier": 1,
        "soldo": 2000,
        "color": discord.Color.from_rgb(149, 165, 166),  # Cinza Prata
        "desc": "Recruta em período de provação e teste de lealdade."
    },
    {
        "name": "Guarda",
        "division": "IV. Tropa & Recrutamento",
        "emoji": "🛡️",
        "tier": 2,
        "soldo": 3000,
        "color": discord.Color.from_rgb(26, 188, 156),  # Turquesa
        "desc": "Soldado veterano juramentado. Executa patrulhas, combate de linha e escoltas."
    },

    # III. CORPO DE OFICIAIS
    {
        "name": "Mestre de Armas",
        "division": "III. Corpo de Oficiais",
        "emoji": "🪖",
        "tier": 3,
        "soldo": 3500,
        "color": discord.Color.from_rgb(52, 152, 219),  # Azul Aço
        "desc": "Responsável pelo treinamento diário, disciplina da tropa e aprovação de novos combatentes."
    },
    {
        "name": "Capitão",
        "division": "III. Corpo de Oficiais",
        "emoji": "⚔️",
        "tier": 4,
        "soldo": 4000,
        "color": discord.Color.from_rgb(155, 89, 182),  # Roxo Real
        "desc": "Oficial experiente responsável pela execução de ordens táticas, gestão de contingente e liderança direta das escalas de serviço."
    },
    {
        "name": "Alto-Capitão",
        "division": "III. Corpo de Oficiais",
        "emoji": "⚜️",
        "tier": 5,
        "soldo": 4500,
        "color": discord.Color.from_rgb(230, 126, 34),  # Laranja Nobre
        "desc": "O oficial mais graduado e condecorado da guarnição. Atua como braço direito dos comandantes de divisão, coordena as operações conjuntas entre os capitães e é o herdeiro direto de qualquer vaga aberta no comando divisional."
    },

    # II. COMANDANTES DE DIVISÃO
    {
        "name": "Comandante",
        "division": "II. Comandantes de Divisão",
        "emoji": "🐺",
        "tier": 6,
        "soldo": 5000,
        "color": discord.Color.from_rgb(39, 174, 96),  # Verde Floresta
        "desc": "Lidera as operações de comando, divisão territorial e proteção das rotas comerciais."
    },
    {
        "name": "Comandante da Guarda Real",
        "division": "II. Comandantes de Divisão",
        "emoji": "🛡️",
        "tier": 7,
        "soldo": 5000,
        "color": discord.Color.from_rgb(192, 57, 43),  # Carmesim Real
        "desc": "Tropa de choque e elite do feudo. Responsável pela Guarda Real, repressão pesada e proteção do Trono."
    },

    # I. ALTO COMANDO
    {
        "name": "Lorde Comandante",
        "division": "I. Alto Comando",
        "emoji": "👑",
        "tier": 8,
        "soldo": 5500,
        "color": discord.Color.from_rgb(241, 196, 15),  # Dourado Supremo
        "desc": "Autoridade suprema do feudo. Dita a lei marcial, administra o tesouro da caserna e responde apenas ao Trono."
    }
]

GUARD_RANK_NAMES = [r["name"] for r in GUARD_RANKS]

# Mapeamento Oficial de IDs / Tags do Discord para Patentes da Guarda
ROLE_ID_TO_RANK = {
    ROLE_ID_LORDE_COMANDANTE: "Lorde Comandante",
    ROLE_ID_GUARDA_REAL: "Comandante da Guarda Real",
    ROLE_ID_COMANDANTE: "Comandante",
    ROLE_ID_CAPITAO_REAL: "Capitão",
    ROLE_ID_CAPITAO: "Capitão",
    ROLE_ID_MESTRE_DE_ARMAS: "Mestre de Armas",
    ROLE_ID_GUARDA: "Guarda",
}


def get_guard_rank_info(rank_name: str) -> Dict:
    """Retorna os metadados da patente oficial da Guarda."""
    for r in GUARD_RANKS:
        if r["name"].lower() == (rank_name or "").lower():
            return r
    for r in GUARD_RANKS:
        if r["name"].lower() in (rank_name or "").lower() or (rank_name or "").lower() in r["name"].lower():
            return r
    return GUARD_RANKS[0]


def get_service_days(joined_at_raw) -> int:
    """Calcula o número de dias de serviço do soldado."""
    if not joined_at_raw:
        return 0
    try:
        if isinstance(joined_at_raw, str):
            dt = datetime.fromisoformat(joined_at_raw.replace("Z", "+00:00"))
        else:
            dt = joined_at_raw

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        delta = now - dt
        return max(0, delta.days)
    except Exception:
        return 0


def format_service_time(joined_at_raw) -> str:
    """Calcula e formata o tempo de serviço militar na Guarda de forma concisa."""
    if not joined_at_raw:
        return "Recente"
    try:
        if isinstance(joined_at_raw, str):
            dt = datetime.fromisoformat(joined_at_raw.replace("Z", "+00:00"))
        else:
            dt = joined_at_raw

        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)

        now = datetime.now(timezone.utc)
        delta = now - dt
        days = max(0, delta.days)

        if days == 0:
            hours = max(1, delta.seconds // 3600)
            return f"{hours}h de serviço"
        elif days < 7:
            return f"{days} dia{'s' if days > 1 else ''}"
        elif days < 30:
            weeks = days // 7
            rem_days = days % 7
            text = f"{weeks} sem{'s' if weeks > 1 else ''}"
            if rem_days > 0:
                text += f" {rem_days}d"
            return f"{text} ({days}d)"
        else:
            months = days // 30
            rem_days = days % 30
            text = f"{months} mês{'es' if months > 1 else ''}"
            if rem_days > 0:
                text += f" {rem_days}d"
            return f"{text} ({days}d)"
    except Exception:
        return str(joined_at_raw)[:10]


async def sync_guard_rank_role(guild: discord.Guild, member: discord.Member, new_rank_name: str):
    """Sincroniza os cargos oficiais da Guarda no Discord."""
    rank_names_set = set(GUARD_RANK_NAMES)

    to_remove = [r for r in member.roles if r.name in rank_names_set and r.name != new_rank_name]
    if to_remove:
        try:
            await member.remove_roles(*to_remove, reason="Atualização de patente oficial da Guarda")
        except discord.Forbidden:
            pass

    target_role = discord.utils.get(guild.roles, name=new_rank_name)
    if target_role and target_role not in member.roles:
        try:
            await member.add_roles(target_role, reason="Atribuição de patente oficial da Guarda")
        except discord.Forbidden:
            pass

    settings = await db.get_guild_settings(guild.id) or {}
    role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
    if role_guarda_id:
        role_guarda = guild.get_role(role_guarda_id)
        if role_guarda and role_guarda not in member.roles:
            try:
                await member.add_roles(role_guarda, reason="Guarda ativo")
            except discord.Forbidden:
                pass


async def get_all_guild_guards(guild: discord.Guild) -> Dict[int, Dict]:
    """Coleta, sincroniza e classifica todos os soldados da Guarda por sua patente canônica mais alta."""
    db_members = await db.get_all_clan_members(guild.id)
    settings = await db.get_guild_settings(guild.id) or {}
    role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
    role_capitao_id = settings.get("role_capitao_id") or ROLE_ID_CAPITAO
    
    # Mapeamento de variações de cargos por nome
    role_aliases = {
        "recruta da guarda": "Recruta",
        "recruta": "Recruta",
        "guarda de riften": "Guarda",
        "guarda": "Guarda",
        "mestre de armas": "Mestre de Armas",
        "mestre das armas": "Mestre de Armas",
        "mestre de arma": "Mestre de Armas",
        "capitão da guarda": "Capitão",
        "capitão": "Capitão",
        "capitao da guarda": "Capitão",
        "capitao": "Capitão",
        "alto-capitão": "Alto-Capitão",
        "alto capitão": "Alto-Capitão",
        "alto-capitao": "Alto-Capitão",
        "alto capitao": "Alto-Capitão",
        "comandante": "Comandante",
        "comandante das fronteiras & caça": "Comandante",
        "comandante das fronteiras e caça": "Comandante",
        "comandante de divisão": "Comandante",
        "comandante de divisao": "Comandante",
        "comandante da guarda real": "Comandante da Guarda Real",
        "guarda real": "Comandante da Guarda Real",
        "comandante dos cavaleiros negros": "Comandante da Guarda Real",
        "cavaleiros negros": "Comandante da Guarda Real",
        "lorde comandante": "Lorde Comandante",
        "lord comandante": "Lorde Comandante",
    }

    all_guards: Dict[int, Dict] = {}

    # 1. Carrega membros do banco
    for m in db_members:
        raw_rank = m.get("rank_name", "").strip().lower()
        if raw_rank in role_aliases:
            canon_rank = role_aliases[raw_rank]
            if canon_rank == "Recruta":
                canon_rank = "Guarda"

            all_guards[m["user_id"]] = {
                "user_id": m["user_id"],
                "char_name": m.get("char_name", ""),
                "rank_name": canon_rank,
                "joined_at": m.get("joined_at")
            }

    # 2. Coleta membros do servidor (incluindo busca direta nos cargos conhecidos)
    target_members = set(guild.members)
    for r_id in ROLE_ID_TO_RANK.keys():
        r_obj = guild.get_role(r_id)
        if r_obj:
            for m in r_obj.members:
                target_members.add(m)

    for rank_item in GUARD_RANKS:
        r_obj = discord.utils.get(guild.roles, name=rank_item["name"])
        if r_obj:
            for m in r_obj.members:
                target_members.add(m)

    # 3. Varre os membros e classifica pela patente mais alta (maior Tier)
    for member in target_members:
        if member.bot:
            continue

        matched_ranks = []

        # Prioridade 1: Mapeamento por ID de cargo / Tag oficial
        for r in member.roles:
            if r.id in ROLE_ID_TO_RANK:
                matched_ranks.append(get_guard_rank_info(ROLE_ID_TO_RANK[r.id]))

        # Prioridade 2: Cargos configurados no banco
        for r in member.roles:
            if role_capitao_id and r.id == role_capitao_id:
                matched_ranks.append(get_guard_rank_info("Capitão"))
            elif role_guarda_id and r.id == role_guarda_id:
                matched_ranks.append(get_guard_rank_info("Guarda"))

        # Prioridade 3: Varredura por nome/aliases de cargos
        member_role_names = [r.name.lower() for r in member.roles]
        for r_name in member_role_names:
            if r_name in role_aliases:
                matched_ranks.append(get_guard_rank_info(role_aliases[r_name]))

        if matched_ranks:
            # Seleciona a patente de MAIOR TIER
            best_rank = max(matched_ranks, key=lambda x: x["tier"])
            matched_rank = best_rank["name"]
            if matched_rank == "Recruta":
                matched_rank = "Guarda"

            # Identifica a data de entrada do soldado
            joined_time = member.joined_at
            existing_db = next((m for m in db_members if m["user_id"] == member.id), None)
            if existing_db and existing_db.get("joined_at"):
                joined_time = existing_db["joined_at"]

            existing = all_guards.get(member.id)
            if not existing or get_guard_rank_info(existing.get("rank_name", ""))["tier"] <= best_rank["tier"]:
                all_guards[member.id] = {
                    "user_id": member.id,
                    "char_name": member.display_name,
                    "rank_name": matched_rank,
                    "joined_at": joined_time
                }
                try:
                    await db.register_or_update_clan_member(
                        user_id=member.id,
                        guild_id=guild.id,
                        char_name=member.display_name,
                        rank_name=matched_rank,
                        notes="Auto-sincronizado dos cargos do Discord"
                    )
                except Exception:
                    pass

    return all_guards


async def generate_hierarchy_embed(guild: discord.Guild) -> discord.Embed:
    """Gera o Embed rico e oficial do Quadro Geral da Guarda de Riften sincronizado com o Discord."""
    all_guards = await get_all_guild_guards(guild)

    # Agrupa por patente oficial
    rank_groups: Dict[str, List[Dict]] = {r["name"]: [] for r in reversed(GUARD_RANKS)}
    for g_id, g_data in all_guards.items():
        r_name = g_data["rank_name"]
        if r_name in rank_groups:
            rank_groups[r_name].append(g_data)
        else:
            rank_groups["Guarda"].append(g_data)

    total_guardas = len(all_guards)

    embed = clan_embed(
        "🏰 COMUNICADO OFICIAL DA GUARDA DE RIFTEN",
        "**\"MURALHAS NÃO RECUAM.\"**\n"
        "*Por ordem do Alto Comando, é divulgada a cadeia de comando e efetivo militar de Riften:*\n\n"
        f"👥 **Efetivo Total da Guarda:** `{total_guardas}` combatentes juramentados\n"
        f"───────────────────────────"
    )

    # I. ALTO COMANDO
    lorde_members = rank_groups.get("Lorde Comandante", [])
    if lorde_members:
        lorde_lines = [f"• <@{s['user_id']}> — ⏱️ *{format_service_time(s.get('joined_at'))}*" for s in lorde_members]
    else:
        lorde_lines = ["• *Posto vago — Respondendo ao Trono de Riften*"]
    
    embed.add_field(
        name="👑 I. ALTO COMANDO",
        value=f"👑 **Lorde Comandante**\n" + "\n".join(lorde_lines) + "\n*Autoridade suprema do feudo e tesouro da caserna.*",
        inline=False
    )

    # II. COMANDANTES DE DIVISÃO
    div_sections = []
    for div_name, div_emoji in [("Comandante da Guarda Real", "🛡️"), ("Comandante", "🐺")]:
        mems = rank_groups.get(div_name, [])
        count_str = f" ({len(mems)})" if mems else " (0)"
        lines = [f"{div_emoji} **{div_name}**{count_str}"]
        if mems:
            for s in mems:
                lines.append(f"• <@{s['user_id']}> — ⏱️ *{format_service_time(s.get('joined_at'))}*")
        else:
            lines.append("• *Posto vago*")
        div_sections.append("\n".join(lines))

    embed.add_field(
        name="🛡️ II. COMANDANTES DE DIVISÃO",
        value="\n\n".join(div_sections),
        inline=False
    )

    # III. CORPO DE OFICIAIS
    oficiais_sections = []
    for of_name, of_emoji in [("Alto-Capitão", "⚜️"), ("Capitão", "⚔️"), ("Mestre de Armas", "🪖")]:
        mems = rank_groups.get(of_name, [])
        count_str = f" ({len(mems)})" if mems else " (0)"
        lines = [f"{of_emoji} **{of_name}**{count_str}"]
        if mems:
            for s in mems[:6]:
                lines.append(f"• <@{s['user_id']}> — ⏱️ *{format_service_time(s.get('joined_at'))}*")
            if len(mems) > 6:
                lines.append(f"*...e mais {len(mems) - 6} oficiais*")
        else:
            lines.append("• *Nenhum oficial*")
        oficiais_sections.append("\n".join(lines))

    embed.add_field(
        name="⚜️ III. CORPO DE OFICIAIS",
        value="\n\n".join(oficiais_sections),
        inline=False
    )

    # IV. TROPA (APENAS GUARDAS)
    guardas_mems = rank_groups.get("Guarda", []) + rank_groups.get("Recruta", [])
    count_str = f" ({len(guardas_mems)})" if guardas_mems else " (0)"
    tropa_lines = [f"🛡️ **Guarda**{count_str}"]
    if guardas_mems:
        for s in guardas_mems[:15]:
            tropa_lines.append(f"• <@{s['user_id']}> — ⏱️ *{format_service_time(s.get('joined_at'))}*")
        if len(guardas_mems) > 15:
            tropa_lines.append(f"*...e mais {len(guardas_mems) - 15} soldados na muralha*")
    else:
        tropa_lines.append("• *Nenhum soldado juramentado*")

    embed.add_field(
        name="🛡️ IV. TROPA & CORPO DE COMBATE",
        value="\n".join(tropa_lines),
        inline=False
    )

    now_utc = datetime.now(timezone.utc)
    embed.set_footer(text=f"🔄 Atualizado a cada 2 min • Última atualização: {now_utc.strftime('%H:%M:%S UTC')} • Riften forja lendas")
    return embed


# ==============================================================================
# VIEW PERSISTENTE DO PAINEL FIXO DE HIERARQUIA
# ==============================================================================
class GuardHierarchyPanelView(discord.ui.View):
    """View persistente afixada na mensagem do painel de hierarquia."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Atualizar Agora", style=discord.ButtonStyle.secondary, emoji="🔄", custom_id="guard_panel:refresh")
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        embed = await generate_hierarchy_embed(interaction.guild)
        try:
            await interaction.message.edit(embed=embed, view=self)
            await interaction.followup.send("✅ Painel militar atualizado com sucesso!", ephemeral=True)
        except Exception as e:
            try:
                await interaction.followup.send(f"❌ Erro ao atualizar mensagem: {e}", ephemeral=True)
            except Exception:
                pass

    @discord.ui.button(label="Tabela de Soldos", style=discord.ButtonStyle.primary, emoji="💰", custom_id="guard_panel:soldos")
    async def soldos_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        embed = clan_embed(
            "💰 Tabela Oficial de Soldos — Guarda de Riften",
            "Remuneração oficial estipulada pela Caserna por patente militar:\n───────────────────────────"
        )
        for r in reversed(GUARD_RANKS):
            embed.add_field(
                name=f"{r['emoji']} {r['name']} ({r['division']})",
                value=f"💵 **Soldo:** `{r['soldo']:,} moedas`\n📝 *{r['desc']}*",
                inline=False
            )
        try:
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception:
            pass


# ==============================================================================
# GERAÇÃO DO EMBED DO PAINEL DO QUARTEL (DIVISÃO DE FORTALEZAS)
# ==============================================================================
async def generate_barracks_embed(guild: discord.Guild) -> discord.Embed:
    """Gera o Embed rico do Painel do Quartel com a divisão dos guardas pelas Fortalezas GreenWell e Mistveil."""
    role_gw, role_mv = await get_or_create_fortress_roles(guild)
    
    # 1. Carrega todos os guardas com classificação militar oficial
    db_members = await db.get_all_clan_members(guild.id)
    settings = await db.get_guild_settings(guild.id) or {}
    role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
    role_capitao_id = settings.get("role_capitao_id") or ROLE_ID_CAPITAO

    role_aliases = {
        "recruta da guarda": "Recruta",
        "recruta": "Recruta",
        "guarda de riften": "Guarda",
        "guarda": "Guarda",
        "mestre de armas": "Mestre de Armas",
        "mestre das armas": "Mestre de Armas",
        "mestre de arma": "Mestre de Armas",
        "capitão da guarda": "Capitão",
        "capitão": "Capitão",
        "capitao da guarda": "Capitão",
        "capitao": "Capitão",
        "alto-capitão": "Alto-Capitão",
        "alto capitão": "Alto-Capitão",
        "alto-capitao": "Alto-Capitão",
        "alto capitao": "Alto-Capitão",
        "comandante": "Comandante",
        "comandante das fronteiras & caça": "Comandante",
        "comandante das fronteiras e caça": "Comandante",
        "comandante de divisão": "Comandante",
        "comandante de divisao": "Comandante",
        "comandante da guarda real": "Comandante da Guarda Real",
        "guarda real": "Comandante da Guarda Real",
        "comandante dos cavaleiros negros": "Comandante da Guarda Real",
        "cavaleiros negros": "Comandante da Guarda Real",
        "lorde comandante": "Lorde Comandante",
        "lord comandante": "Lorde Comandante",
    }

    all_guards: Dict[int, Dict] = {}

    for m in db_members:
        raw_rank = m.get("rank_name", "").strip().lower()
        if raw_rank in role_aliases:
            canon_rank = role_aliases[raw_rank]
            if canon_rank in ["Guarda", "Recruta"]:
                days = get_service_days(m.get("joined_at"))
                canon_rank = "Recruta" if days < 7 else "Guarda"

            all_guards[m["user_id"]] = {
                "user_id": m["user_id"],
                "char_name": m.get("char_name", ""),
                "rank_name": canon_rank,
                "joined_at": m.get("joined_at")
            }

    target_members = set(guild.members)
    for r_id in ROLE_ID_TO_RANK.keys():
        r_obj = guild.get_role(r_id)
        if r_obj:
            for m in r_obj.members:
                target_members.add(m)

    for rank_item in GUARD_RANKS:
        r_obj = discord.utils.get(guild.roles, name=rank_item["name"])
        if r_obj:
            for m in r_obj.members:
                target_members.add(m)

    for member in target_members:
        if member.bot:
            continue

        matched_ranks = []
        for r in member.roles:
            if r.id in ROLE_ID_TO_RANK:
                matched_ranks.append(get_guard_rank_info(ROLE_ID_TO_RANK[r.id]))

        for r in member.roles:
            if role_capitao_id and r.id == role_capitao_id:
                matched_ranks.append(get_guard_rank_info("Capitão"))
            elif role_guarda_id and r.id == role_guarda_id:
                matched_ranks.append(get_guard_rank_info("Guarda"))

        member_role_names = [r.name.lower() for r in member.roles]
        for r_name in member_role_names:
            if r_name in role_aliases:
                matched_ranks.append(get_guard_rank_info(role_aliases[r_name]))

        if matched_ranks:
            best_rank = max(matched_ranks, key=lambda x: x["tier"])
            matched_rank = best_rank["name"]

            joined_time = member.joined_at
            existing_db = next((m for m in db_members if m["user_id"] == member.id), None)
            if existing_db and existing_db.get("joined_at"):
                joined_time = existing_db["joined_at"]

            if best_rank["tier"] <= 2:
                days = get_service_days(joined_time)
                if days < 7:
                    matched_rank = "Recruta"
                else:
                    matched_rank = "Guarda"

            existing = all_guards.get(member.id)
            if not existing or get_guard_rank_info(existing.get("rank_name", ""))["tier"] <= best_rank["tier"]:
                all_guards[member.id] = {
                    "user_id": member.id,
                    "char_name": member.display_name,
                    "rank_name": matched_rank,
                    "joined_at": joined_time
                }

    # 2. Divide os soldados entre as duas fortalezas
    greenwell_soldiers = []
    mistveil_soldiers = []
    unassigned_soldiers = []

    for g_id, g_data in all_guards.items():
        member_obj = guild.get_member(g_id)
        if not member_obj:
            unassigned_soldiers.append(g_data)
            continue

        has_gw = role_gw and role_gw in member_obj.roles
        has_mv = role_mv and role_mv in member_obj.roles

        if has_gw and not has_mv:
            greenwell_soldiers.append(g_data)
        elif has_mv and not has_gw:
            mistveil_soldiers.append(g_data)
        elif has_gw and has_mv:
            greenwell_soldiers.append(g_data)
        else:
            unassigned_soldiers.append(g_data)

    # Ordena por patente (Tier maior primeiro)
    greenwell_soldiers.sort(key=lambda x: get_guard_rank_info(x["rank_name"])["tier"], reverse=True)
    mistveil_soldiers.sort(key=lambda x: get_guard_rank_info(x["rank_name"])["tier"], reverse=True)
    unassigned_soldiers.sort(key=lambda x: get_guard_rank_info(x["rank_name"])["tier"], reverse=True)

    total_guardas = len(all_guards)

    embed = clan_embed(
        "🏰 QUARTEL GENERAL DA GUARDA DE RIFTEN",
        "**\"MURALHAS NÃO RECUAM. VIGILÂNCIA ETERNA.\"**\n"
        "*Quadro operacional de alocação de tropas nas duas grandes fortalezas do feudo:*\n\n"
        f"👥 **Contingente Total da Guarda:** `{total_guardas}` soldados\n"
        f"🌲 **Fortaleza GreenWell:** `{len(greenwell_soldiers)}` combatentes\n"
        f"🌫️ **Fortaleza Mistveil:** `{len(mistveil_soldiers)}` combatentes\n"
        f"🛡️ **Aguardando Designação:** `{len(unassigned_soldiers)}` soldados\n"
        f"───────────────────────────"
    )

    # Campo GreenWell
    if greenwell_soldiers:
        gw_lines = []
        for s in greenwell_soldiers[:8]:
            r_info = get_guard_rank_info(s["rank_name"])
            gw_lines.append(f"• <@{s['user_id']}> — {r_info['emoji']} **{s['rank_name']}** (`{format_service_time(s.get('joined_at'))}`)")
        if len(greenwell_soldiers) > 8:
            gw_lines.append(f"*...e mais {len(greenwell_soldiers) - 8} soldados na muralha*")
    else:
        gw_lines = ["• *Nenhum soldado alocado nesta fortaleza.*"]

    embed.add_field(
        name=f"🌲 FORTALEZA GREENWELL ({len(greenwell_soldiers)})",
        value=(
            f"🛡️ **Tag Oficial:** {role_gw.mention if role_gw else '`Fortaleza GreenWell`'}\n"
            f"📜 **Missão:** *Patrulha das rotas florestais, caça de fronteira e proteção externa de Riften.*\n\n"
            + "\n".join(gw_lines)
        ),
        inline=False
    )

    # Campo Mistveil
    if mistveil_soldiers:
        mv_lines = []
        for s in mistveil_soldiers[:8]:
            r_info = get_guard_rank_info(s["rank_name"])
            mv_lines.append(f"• <@{s['user_id']}> — {r_info['emoji']} **{s['rank_name']}** (`{format_service_time(s.get('joined_at'))}`)")
        if len(mistveil_soldiers) > 8:
            mv_lines.append(f"*...e mais {len(mistveil_soldiers) - 8} soldados na muralha*")
    else:
        mv_lines = ["• *Nenhum soldado alocado nesta fortaleza.*"]

    embed.add_field(
        name=f"🌫️ FORTALEZA MISTVEIL ({len(mistveil_soldiers)})",
        value=(
            f"🛡️ **Tag Oficial:** {role_mv.mention if role_mv else '`Fortaleza Mistveil`'}\n"
            f"📜 **Missão:** *Bastião central, segurança do Trono, defesa dos portões internos e repressão pesada.*\n\n"
            + "\n".join(mv_lines)
        ),
        inline=False
    )

    if unassigned_soldiers:
        un_lines = [f"• <@{s['user_id']}> ({get_guard_rank_info(s['rank_name'])['emoji']} `{s['rank_name']}`)" for s in unassigned_soldiers[:6]]
        if len(unassigned_soldiers) > 6:
            un_lines.append(f"*...e mais {len(unassigned_soldiers) - 6} soldados*")
        embed.add_field(
            name=f"🛡️ AGUARDANDO DESIGNAÇÃO ({len(unassigned_soldiers)})",
            value="\n".join(un_lines),
            inline=False
        )

    now_utc = datetime.now(timezone.utc)
    embed.set_footer(text=f"🔄 Auto-sincronizado a cada 2 min • Última atualização: {now_utc.strftime('%H:%M:%S UTC')} • Caserna de Riften")
    return embed


# ==============================================================================
# MODALS & VIEWS DO PAINEL DO QUARTEL
# ==============================================================================
class BarracksAssignModal(discord.ui.Modal, title="⚔️ Alocar Soldado na Fortaleza"):
    def __init__(self):
        super().__init__()

    soldado = discord.ui.TextInput(
        label="ID, Menção ou Nome do Soldado",
        placeholder="Ex: @Soldado ou ID numérico do Discord",
        min_length=2,
        max_length=40,
        required=True
    )
    fortaleza = discord.ui.TextInput(
        label="Fortaleza (GreenWell ou Mistveil)",
        placeholder="Digite GreenWell ou Mistveil",
        min_length=4,
        max_length=20,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        val_s = self.soldado.value.strip()
        val_f = self.fortaleza.value.strip().lower()

        target_member = None
        digits = "".join(filter(str.isdigit, val_s))
        if digits:
            target_member = guild.get_member(int(digits))
        if not target_member:
            clean_name = val_s.replace("@", "").lower()
            for m in guild.members:
                if m.name.lower() == clean_name or m.display_name.lower() == clean_name:
                    target_member = m
                    break

        if not target_member or target_member.bot:
            return await interaction.followup.send(
                embed=error_embed("Soldado Inválido", "Não foi possível encontrar este membro no servidor."),
                ephemeral=True
            )

        role_gw, role_mv = await get_or_create_fortress_roles(guild)
        if not role_gw or not role_mv:
            return await interaction.followup.send(
                embed=error_embed("Erro de Cargos", "Não foi possível obter ou criar os cargos de fortaleza."),
                ephemeral=True
            )

        if "green" in val_f or "well" in val_f:
            chosen_role = role_gw
            other_role = role_mv
            fort_name = FORTRESS_GREENWELL
            fort_emoji = "🌲"
        elif "mist" in val_f or "veil" in val_f:
            chosen_role = role_mv
            other_role = role_gw
            fort_name = FORTRESS_MISTVEIL
            fort_emoji = "🌫️"
        else:
            return await interaction.followup.send(
                embed=error_embed("Fortaleza Inválida", "Especifique **GreenWell** ou **Mistveil**."),
                ephemeral=True
            )

        try:
            if other_role and other_role in target_member.roles:
                await target_member.remove_roles(other_role, reason=f"Transferência para {fort_name}")
            if chosen_role and chosen_role not in target_member.roles:
                await target_member.add_roles(chosen_role, reason=f"Alocação na {fort_name} por {interaction.user.name}")
        except discord.Forbidden:
            return await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para gerenciar os cargos deste membro."),
                ephemeral=True
            )

        embed = success_embed(
            "⚔️ Soldado Alocado com Sucesso!",
            f"🎖️ **Soldado:** {target_member.mention} (`{target_member.display_name}`)\n"
            f"{fort_emoji} **Guarnição:** **{fort_name}**\n"
            f"👑 **Oficial Responsável:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class BarracksPanelView(discord.ui.View):
    """View persistente do Painel do Quartel / Divisão de Fortalezas."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fortaleza GreenWell", style=discord.ButtonStyle.success, emoji="🌲", custom_id="barracks:view_greenwell")
    async def view_gw_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        role_gw, _ = await get_or_create_fortress_roles(guild)
        members = role_gw.members if role_gw else []

        embed = clan_embed(
            "🌲 Guarnição da Fortaleza GreenWell",
            f"Efetivo destacado na defesa das fronteiras e rotas de floresta:\n───────────────────────────\n"
            f"👥 **Total:** `{len(members)}` soldados\n\n"
            + ("\n".join(f"• {m.mention} (`{m.display_name}`)" for m in members[:25]) if members else "*Nenhum soldado destacado nesta guarnição.*")
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Fortaleza Mistveil", style=discord.ButtonStyle.primary, emoji="🌫️", custom_id="barracks:view_mistveil")
    async def view_mv_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        _, role_mv = await get_or_create_fortress_roles(guild)
        members = role_mv.members if role_mv else []

        embed = clan_embed(
            "🌫️ Guarnição da Fortaleza Mistveil",
            f"Efetivo destacado no bastião central e segurança do Trono:\n───────────────────────────\n"
            f"👥 **Total:** `{len(members)}` soldados\n\n"
            + ("\n".join(f"• {m.mention} (`{m.display_name}`)" for m in members[:25]) if members else "*Nenhum soldado destacado nesta guarnição.*")
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Minha Fortaleza", style=discord.ButtonStyle.secondary, emoji="🪖", custom_id="barracks:my_fortress")
    async def my_fortress_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        member = interaction.user

        role_gw, role_mv = await get_or_create_fortress_roles(guild)
        has_gw = role_gw and role_gw in member.roles
        has_mv = role_mv and role_mv in member.roles

        if has_gw:
            status = "🌲 **Fortaleza GreenWell** *(Fronteiras & Caça)*"
        elif has_mv:
            status = "🌫️ **Fortaleza Mistveil** *(Bastião Central & Trono)*"
        else:
            status = "🛡️ *Não alocado em nenhuma fortaleza ainda.*"

        embed = clan_embed(
            "🪖 Sua Alocação Militar no Quartel",
            f"👤 **Soldado:** {member.mention}\n"
            f"🏰 **Fortaleza Atual:** {status}\n\n"
            f"*(Caso precise de transferência de guarnição, consulte um Capitão ou Comandante)*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Alocar Soldado", style=discord.ButtonStyle.secondary, emoji="⚔️", custom_id="barracks:assign_btn")
    async def assign_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        officer_names = {
            "lorde comandante", "lord comandante", "comandante da guarda real",
            "guarda real", "comandante", "alto-capitão", "alto capitão",
            "capitão", "capitao", "mestre de armas", "mestre das armas"
        }
        user_roles = {r.name.lower() for r in interaction.user.roles}
        officer_ids = {
            ROLE_ID_LORDE_COMANDANTE, ROLE_ID_GUARDA_REAL, ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL, ROLE_ID_CAPITAO, ROLE_ID_MESTRE_DE_ARMAS
        }
        user_ids = {r.id for r in interaction.user.roles}

        is_officer = interaction.user.guild_permissions.administrator or bool(officer_ids.intersection(user_ids)) or bool(officer_names.intersection(user_roles))
        if not is_officer:
            return await interaction.response.send_message("❌ Apenas Oficiais e Capitães da Guarda podem alocar soldados nas fortalezas.", ephemeral=True)

        await interaction.response.send_modal(BarracksAssignModal())

    @discord.ui.button(label="Atualizar Quartel", style=discord.ButtonStyle.secondary, emoji="🔄", custom_id="barracks:refresh")
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        embed = await generate_barracks_embed(interaction.guild)
        try:
            await interaction.message.edit(embed=embed, view=self)
            await interaction.followup.send("✅ Painel do Quartel atualizado com sucesso!", ephemeral=True)
        except Exception as e:
            try:
                await interaction.followup.send(f"❌ Erro ao atualizar mensagem: {e}", ephemeral=True)
            except Exception:
                pass


# ==============================================================================
# GERAÇÃO DO EMBED DO PAINEL DE RELATÓRIOS (PRISÕES, PROCURADOS & DECRETOS)
# ==============================================================================
async def generate_guard_reports_embed(guild: discord.Guild) -> discord.Embed:
    """Gera o Embed rico do Painel Central de Relatórios Militares da Guarda de Riften."""
    stats = await db.get_guard_reports_stats(guild.id)
    recent_arrests = await db.get_guard_arrests(guild.id, limit=3, status="Preso")
    recent_wanted = await db.get_guard_wanted(guild.id, status="Ativo")
    recent_decrees = await db.get_guard_decrees(guild.id, limit=3)

    embed = clan_embed(
        "📋 CENTRAL DE RELATÓRIOS & DECRETOS — GUARDA DE RIFTEN",
        "**\"A LEI É O ESCUDO DE RIFTEN. A ORDEM É A NOSSA ESPADA.\"**\n"
        "*Painel oficial de controle criminal, registro de ocorrências, mandados de captura e leis marciais:*\n\n"
        f"🔒 **Prisioneiros nas Masmorras:** `{stats['active_arrests']}` *(Total histórico: {stats['total_arrests']})*\n"
        f"🎯 **Foragidos Procurados:** `{stats['active_wanted']}` mandados em aberto\n"
        f"👑 **Decretos do Lorde Comandante:** `{stats['total_decrees']}` éditos publicados\n"
        f"───────────────────────────"
    )

    # 1. Prisões Recentes
    if recent_arrests:
        arrest_lines = []
        for a in recent_arrests:
            dt = str(a.get('created_at', ''))[:10]
            arrest_lines.append(f"• 🔒 **{a['prisoner_name']}** — Crime: *{a['crime']}* | Pena: `{a['sentence']}` por <@{a['officer_id']}> [{dt}]")
        arrest_text = "\n".join(arrest_lines)
    else:
        arrest_text = "• *Nenhum prisioneiro detido nas celas no momento.*"

    embed.add_field(
        name=f"🔒 PRISÕES RECENTES ({len(recent_arrests)})",
        value=f"{arrest_text}\n*Use o botão abaixo para registrar novas ocorrências e detenções.*",
        inline=False
    )

    # 2. Mural de Procurados
    if recent_wanted:
        wanted_lines = []
        for w in recent_wanted[:3]:
            wanted_lines.append(f"• 🎯 **{w['target_name']}** — 💰 `{w['bounty']:,} moedas` | Perigo: **{w['danger_level']}**\n  ↳ *Crimes:* {w['crimes']}")
        if len(recent_wanted) > 3:
            wanted_lines.append(f"*...e mais {len(recent_wanted) - 3} foragidos no mural*")
        wanted_text = "\n".join(wanted_lines)
    else:
        wanted_text = "• *Nenhum fugitivo com recompensa ativa no momento.*"

    embed.add_field(
        name=f"🎯 MURAL DE PROCURADOS ({stats['active_wanted']})",
        value=f"{wanted_text}\n*Consulte o mural completo ou adicione novos mandados de captura.*",
        inline=False
    )

    # 3. Decretos do Lorde Comandante
    if recent_decrees:
        decree_lines = []
        for d in recent_decrees:
            dt = str(d.get('created_at', ''))[:10]
            decree_lines.append(f"• 📜 **Decreto nº {d['decree_number']:03d}** — *\"{d['title']}\"* por <@{d['author_id']}> [{dt}]")
        decree_text = "\n".join(decree_lines)
    else:
        decree_text = "• *Nenhum decreto especial registrado ainda.*"

    embed.add_field(
        name=f"👑 DECRETOS DO LORDE COMANDANTE ({stats['total_decrees']})",
        value=f"{decree_text}\n*Éditos solenes, leis marciais e regulamentos da Caserna.*",
        inline=False
    )

    now_utc = datetime.now(timezone.utc)
    embed.set_footer(text=f"🔄 Atualizado automaticamente • {now_utc.strftime('%H:%M:%S UTC')} • Caserna de Riften")
    return embed


# ==============================================================================
# MODALS DO PAINEL DE RELATÓRIOS MILITARES
# ==============================================================================
class ArrestRegistrationModal(discord.ui.Modal, title="🔒 Registrar Prisão / Boletim"):
    prisoner = discord.ui.TextInput(
        label="Nome do Prisioneiro / Infrator",
        placeholder="Ex: Alden Grey ou @Membro",
        min_length=2,
        max_length=60,
        required=True
    )
    crime = discord.ui.TextInput(
        label="Crime / Infração Cometida",
        placeholder="Ex: Roubo de mercadorias no mercado, contrabando, agressão...",
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=500,
        required=True
    )
    sentence = discord.ui.TextInput(
        label="Sentença / Tempo de Cela / Fiança",
        placeholder="Ex: 30 minutos na masmorra ou Fiança de 1.000 moedas",
        min_length=3,
        max_length=100,
        required=True
    )
    notes = discord.ui.TextInput(
        label="Observações / Apreensões (Opcional)",
        placeholder="Ex: Apreendida 1 adaga enferrujada e 50 moedas roubadas.",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        p_name = self.prisoner.value.strip()
        c_desc = self.crime.value.strip()
        s_desc = self.sentence.value.strip()
        n_desc = self.notes.value.strip()

        arrest_id = await db.add_guard_arrest(
            guild_id=guild.id,
            prisoner_name=p_name,
            crime=c_desc,
            sentence=s_desc,
            officer_id=interaction.user.id,
            notes=n_desc,
            status="Preso"
        )

        # Boletim oficial formatado
        report_embed = clan_embed(
            f"🔒 BOLETIM DE PRISÃO #{arrest_id:04d} — GUARDA DE RIFTEN",
            f"Uma nova detenção foi executada e registrada nos livros da Caserna!\n───────────────────────────\n"
            f"👤 **Prisioneiro/Réu:** `{p_name}`\n"
            f"⚔️ **Oficial Responsável:** {interaction.user.mention}\n"
            f"⚖️ **Crime Cometido:** {c_desc}\n"
            f"⛓️ **Pena / Sentença:** `{s_desc}`\n"
            f"📝 **Observações:** *{n_desc or 'Nenhuma'}*\n"
            f"📍 **Status Atual:** 🔒 **Preso na Masmorra**\n"
            f"⏱️ **Data:** <t:{int(datetime.now(timezone.utc).timestamp())}:F>"
        )
        report_embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3233/3233497.png")

        # Envia no canal oficial de Relatórios de Prisões
        target_chan = guild.get_channel(CHANNEL_ID_RELATORIO_PRISOES) or discord.utils.get(guild.text_channels, name="ʀᴇʟᴀᴛᴏʀɪᴏ-ᴅᴇ-ᴘʀɪsõᴇs")
        if target_chan:
            try:
                await target_chan.send(embed=report_embed)
            except Exception:
                pass
        elif interaction.channel:
            try:
                await interaction.channel.send(embed=report_embed)
            except Exception:
                pass

        await interaction.followup.send(
            embed=success_embed(
                "Prisão Registrada com Sucesso!",
                f"O Boletim de Prisão **#{arrest_id:04d}** para `{p_name}` foi lavrado e publicado em <#{CHANNEL_ID_RELATORIO_PRISOES}>."
            ),
            ephemeral=True
        )


class WantedRegistrationModal(discord.ui.Modal, title="🎯 Adicionar ao Mural de Procurados"):
    target_name = discord.ui.TextInput(
        label="Nome do Foragido / Suspeito",
        placeholder="Ex: Vex o Mão-Leve",
        min_length=2,
        max_length=60,
        required=True
    )
    crimes = discord.ui.TextInput(
        label="Crimes Cometidos / Mandado de Prisão",
        placeholder="Ex: Furto ao tesouro do Jarl, deserção, conspiração...",
        style=discord.TextStyle.paragraph,
        min_length=5,
        max_length=500,
        required=True
    )
    bounty = discord.ui.TextInput(
        label="Recompensa (Moedas de Ouro)",
        placeholder="Ex: 5000",
        default="1000",
        min_length=1,
        max_length=10,
        required=True
    )
    danger_level = discord.ui.TextInput(
        label="Nível de Perigo",
        placeholder="Baixo, Médio, Alto ou Extremo ⚠️",
        default="Médio",
        min_length=3,
        max_length=30,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        t_name = self.target_name.value.strip()
        c_desc = self.crimes.value.strip()
        d_level = self.danger_level.value.strip()
        
        try:
            b_val = int("".join(filter(str.isdigit, self.bounty.value)))
        except ValueError:
            b_val = 1000

        wanted_id = await db.add_guard_wanted(
            guild_id=guild.id,
            target_name=t_name,
            bounty=b_val,
            crimes=c_desc,
            danger_level=d_level,
            reported_by=interaction.user.id
        )

        wanted_embed = error_embed(
            f"🎯 PROCURADO(A) VIVO OU MORTO: {t_name.upper()} 🎯",
            f"**MANDADO DE CAPTURA EMITIDO PELA GUARDA DE RIFTEN**\n───────────────────────────\n"
            f"👤 **Nome do Foragido:** `{t_name}`\n"
            f"💰 **Recompensa Oficial:** `💎 {b_val:,} Moedas de Ouro`\n"
            f"⚠️ **Nível de Perigo:** **{d_level}**\n"
            f"📜 **Crimes Imputados:** *{c_desc}*\n"
            f"🛡️ **Emitido por:** {interaction.user.mention}\n"
            f"📍 **Status:** 🔴 **PROCURADO(A)**\n"
            f"───────────────────────────\n"
            f"*Qualquer cidadão ou caçador de recompensas que trouxer o indivíduo perante a guarda receberá a recompensa integral.*"
        )
        wanted_embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1076/1076332.png")

        # Publica no canal oficial do Mural de Procurados
        target_chan = guild.get_channel(CHANNEL_ID_MURAL_PROCURADOS) or discord.utils.get(guild.text_channels, name="ᴍᴜʀᴀʟ-ᴅᴇ-ᴘʀᴏᴄᴜʀᴀᴅᴏs")
        if target_chan:
            try:
                await target_chan.send(embed=wanted_embed)
            except Exception:
                pass
        elif interaction.channel:
            try:
                await interaction.channel.send(embed=wanted_embed)
            except Exception:
                pass

        await interaction.followup.send(
            embed=success_embed(
                "Mandado Publicado no Mural!",
                f"O foragido **{t_name}** foi inserido no Mural de Procurados com recompensa de `{b_val:,}` moedas em <#{CHANNEL_ID_MURAL_PROCURADOS}>."
            ),
            ephemeral=True
        )


class DecreeModal(discord.ui.Modal, title="👑 Emitir Decreto do Lorde Comandante"):
    decree_title = discord.ui.TextInput(
        label="Título do Decreto / Lei Marcial",
        placeholder="Ex: Toque de Recolher Noturno nas Muralhas",
        min_length=4,
        max_length=100,
        required=True
    )
    content = discord.ui.TextInput(
        label="Texto Oficial da Ordem / Regulamento",
        placeholder="Pelo poder investido no Alto Comando da Guarda de Riften, decretamos que...",
        style=discord.TextStyle.paragraph,
        min_length=10,
        max_length=1500,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        d_title = self.decree_title.value.strip()
        d_text = self.content.value.strip()

        dec_num = await db.add_guard_decree(
            guild_id=guild.id,
            title=d_title,
            content=d_text,
            author_id=interaction.user.id
        )

        dec_embed = clan_embed(
            f"👑 DECRETO MARCIAL Nº {dec_num:03d} — ALTO COMANDO DE RIFTEN",
            f"**\"POR ORDEM DO LORDE COMANDANTE E DO TRONO DE RIFTEN.\"**\n"
            f"───────────────────────────────────────────\n\n"
            f"📜 **{d_title.upper()}**\n\n"
            f"{d_text}\n\n"
            f"───────────────────────────────────────────\n"
            f"👑 **Promulgado por:** {interaction.user.mention}\n"
            f"🏛️ **Selo do Alto Comando:** *Válido em todo o feudo e fortalezas.*"
        )
        dec_embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/2953/2953363.png")

        # Publica no canal oficial de Decretos do Lorde Comandante
        target_chan = guild.get_channel(CHANNEL_ID_DECRETOS_LORD_COMANDANTE) or discord.utils.get(guild.text_channels, name="ᴅᴇᴄʀᴇᴛᴏs-ᴅᴏ-ʟᴏʀᴅ-ᴄᴏᴍᴀɴᴅᴀɴᴛᴇ")
        if target_chan:
            try:
                await target_chan.send(embed=dec_embed)
            except Exception:
                pass
        elif interaction.channel:
            try:
                await interaction.channel.send(embed=dec_embed)
            except Exception:
                pass

        await interaction.followup.send(
            embed=success_embed(
                "Decreto Promulgado!",
                f"O **Decreto Marcial nº {dec_num:03d}** (*{d_title}*) foi proclamado e publicado em <#{CHANNEL_ID_DECRETOS_LORD_COMANDANTE}>."
            ),
            ephemeral=True
        )


# ==============================================================================
# VIEW PERSISTENTE DO PAINEL DE RELATÓRIOS MILITARES
# ==============================================================================
class GuardReportsPanelView(discord.ui.View):
    """View persistente afixada na mensagem do Painel de Relatórios da Guarda."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Registrar Prisão", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="guard_reports:arrest")
    async def arrest_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ArrestRegistrationModal())

    @discord.ui.button(label="Consultar Prisões", style=discord.ButtonStyle.secondary, emoji="📜", custom_id="guard_reports:arrests_list")
    async def arrests_list_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        arrests = await db.get_guard_arrests(interaction.guild_id, limit=10)
        if not arrests:
            return await interaction.followup.send(
                embed=clan_embed("Masmorras Vazias", "Nenhum registro de prisão encontrado nos arquivos."),
                ephemeral=True
            )

        embed = clan_embed(
            "🔒 Livro de Registros das Masmorras — Riften",
            "Últimas ocorrências e prisões registradas pela guarnição:\n───────────────────────────"
        )
        for a in arrests:
            dt = str(a.get('created_at', ''))[:10]
            status_emoji = "🔒" if a['status'] == "Preso" else "🔓"
            embed.add_field(
                name=f"{status_emoji} Prisão #{a['arrest_id']:04d} — {a['prisoner_name']}",
                value=(
                    f"⚖️ **Crime:** {a['crime']}\n"
                    f"⛓️ **Pena:** `{a['sentence']}`\n"
                    f"🛡️ **Oficial:** <@{a['officer_id']}> | Status: **{a['status']}** [{dt}]"
                ),
                inline=False
            )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Adicionar Procurado", style=discord.ButtonStyle.danger, emoji="🎯", custom_id="guard_reports:wanted_add")
    async def wanted_add_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(WantedRegistrationModal())

    @discord.ui.button(label="Mural de Procurados", style=discord.ButtonStyle.primary, emoji="👁️", custom_id="guard_reports:wanted_list")
    async def wanted_list_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        wanted = await db.get_guard_wanted(interaction.guild_id, status="Ativo")
        if not wanted:
            return await interaction.followup.send(
                embed=success_embed("Mural Limpo", "Não há nenhum foragido procurado ativo no momento. O feudo está em paz!"),
                ephemeral=True
            )

        embed = error_embed(
            "🎯 MURAL DE PROCURADOS — VIVOS OU MORTOS",
            "Mandados de busca e captura emitidos pela Capitania de Riften:\n───────────────────────────"
        )
        for w in wanted:
            dt = str(w.get('created_at', ''))[:10]
            embed.add_field(
                name=f"💀 {w['target_name']} — Recompensa: 💰 {w['bounty']:,} moedas",
                value=(
                    f"⚠️ **Perigo:** `{w['danger_level']}`\n"
                    f"📜 **Crimes:** *{w['crimes']}*\n"
                    f"🛡️ **Emitido por:** <@{w['reported_by']}> [{dt}]"
                ),
                inline=False
            )
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Decretos do Lorde", style=discord.ButtonStyle.success, emoji="👑", custom_id="guard_reports:decrees")
    async def decrees_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        decrees = await db.get_guard_decrees(interaction.guild_id, limit=5)
        
        embed = clan_embed(
            "👑 Decretos Oficiais do Lorde Comandante",
            "Éditos e leis militares atualmente em vigor na guarnição de Riften:\n───────────────────────────"
        )
        if decrees:
            for d in decrees:
                dt = str(d.get('created_at', ''))[:10]
                content_preview = d['content'][:250] + ("..." if len(d['content']) > 250 else "")
                embed.add_field(
                    name=f"📜 Decreto nº {d['decree_number']:03d} — {d['title']}",
                    value=f"{content_preview}\n*Promulgado por <@{d['author_id']}> em {dt}*",
                    inline=False
                )
        else:
            embed.description += "\n*Nenhum decreto registrado ainda.*"

        # Verifica se o usuário é oficial para exibir botão de emitir decreto
        user_roles = {r.name.lower() for r in interaction.user.roles}
        officer_ids = {
            ROLE_ID_LORDE_COMANDANTE, ROLE_ID_GUARDA_REAL, ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL, ROLE_ID_CAPITAO, ROLE_ID_MESTRE_DE_ARMAS
        }
        user_ids = {r.id for r in interaction.user.roles}
        is_officer = interaction.user.guild_permissions.administrator or bool(officer_ids.intersection(user_ids)) or any(
            x in user_roles for x in ["lorde comandante", "lord comandante", "comandante", "capitão", "alto-capitão"]
        )

        view = DecreesView(is_officer=is_officer)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(label="Atualizar", style=discord.ButtonStyle.secondary, emoji="🔄", custom_id="guard_reports:refresh")
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        embed = await generate_guard_reports_embed(interaction.guild)
        try:
            await interaction.message.edit(embed=embed, view=self)
            await interaction.followup.send("✅ Painel de Relatórios atualizado com sucesso!", ephemeral=True)
        except Exception as e:
            try:
                await interaction.followup.send(f"❌ Erro ao atualizar mensagem: {e}", ephemeral=True)
            except Exception:
                pass


class DecreesView(discord.ui.View):
    def __init__(self, is_officer: bool):
        super().__init__(timeout=120)
        if not is_officer:
            self.clear_items()

    @discord.ui.button(label="Emitir Novo Decreto", style=discord.ButtonStyle.primary, emoji="✍️")
    async def create_decree_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(DecreeModal())


class GuardPayrollCog(commands.Cog, name="Guarda & Hierarquia Militar"):
    """Módulo oficial de hierarquia, tempo de serviço, promoções e soldos da Guarda de Riften."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot
        self.check_recruits_promotion_loop.start()
        self.update_fixed_hierarchy_panels_loop.start()

    def cog_unload(self):
        self.check_recruits_promotion_loop.cancel()
        self.update_fixed_hierarchy_panels_loop.cancel()

    async def _refresh_guild_panel(self, guild: discord.Guild):
        """Atualiza as mensagens fixas dos painéis de hierarquia e quartel deste servidor imediatamente."""
        try:
            settings = await db.get_guild_settings(guild.id)
            if not settings:
                return

            # 1. Painel de Hierarquia
            chan_id = settings.get("guard_hierarchy_channel_id")
            msg_id = settings.get("guard_hierarchy_message_id")
            if chan_id and msg_id:
                channel = guild.get_channel(chan_id)
                if channel:
                    try:
                        msg = await channel.fetch_message(msg_id)
                        if msg:
                            embed = await generate_hierarchy_embed(guild)
                            view = GuardHierarchyPanelView()
                            await msg.edit(embed=embed, view=view)
                    except Exception:
                        pass

            # 2. Painel do Quartel (Fortalezas)
            b_chan_id = settings.get("guard_barracks_channel_id")
            b_msg_id = settings.get("guard_barracks_message_id")
            if b_chan_id and b_msg_id:
                b_channel = guild.get_channel(b_chan_id)
                if b_channel:
                    try:
                        b_msg = await b_channel.fetch_message(b_msg_id)
                        if b_msg:
                            b_embed = await generate_barracks_embed(guild)
                            b_view = BarracksPanelView()
                            await b_msg.edit(embed=b_embed, view=b_view)
                    except Exception:
                        pass

            # 3. Painel de Relatórios Militares (Prisões, Procurados, Decretos)
            r_chan_id = settings.get("guard_reports_channel_id")
            r_msg_id = settings.get("guard_reports_message_id")
            if r_chan_id and r_msg_id:
                r_channel = guild.get_channel(r_chan_id)
                if r_channel:
                    try:
                        r_msg = await r_channel.fetch_message(r_msg_id)
                        if r_msg:
                            r_embed = await generate_guard_reports_embed(guild)
                            r_view = GuardReportsPanelView()
                            await r_msg.edit(embed=r_embed, view=r_view)
                    except Exception:
                        pass
        except Exception:
            pass

    async def _get_captains_and_commanders(self, guild: discord.Guild) -> List[discord.Member]:
        officer_roles = [
            "Lorde Comandante",
            "Lord Comandante",
            "Comandante da Guarda Real",
            "Guarda Real",
            "Comandante dos Cavaleiros Negros",
            "Comandante",
            "Alto-Capitão",
            "Capitão",
            "Mestre de Armas",
            "Mestre das Armas"
        ]
        officer_role_ids = {
            ROLE_ID_LORDE_COMANDANTE,
            ROLE_ID_GUARDA_REAL,
            ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL,
            ROLE_ID_CAPITAO,
            ROLE_ID_MESTRE_DE_ARMAS
        }
        officers = set()

        for m in guild.members:
            if m.bot:
                continue
            if any(r.id in officer_role_ids for r in m.roles):
                officers.add(m)
                continue
            if any(r.name in officer_roles for r in m.roles):
                officers.add(m)

        settings = await db.get_guild_settings(guild.id) or {}
        role_capitao_id = settings.get("role_capitao_id")
        if role_capitao_id:
            role_cap = guild.get_role(role_capitao_id)
            if role_cap:
                for m in role_cap.members:
                    if not m.bot:
                        officers.add(m)

        if not officers:
            officers = {m for m in guild.members if m.guild_permissions.administrator and not m.bot}

        return list(officers)

    async def _check_commander_permission(self, interaction: discord.Interaction) -> bool:
        if interaction.user.guild_permissions.administrator:
            return True

        officer_role_names = {
            "lorde comandante",
            "lord comandante",
            "comandante da guarda real",
            "guarda real",
            "comandante dos cavaleiros negros",
            "comandante",
            "alto-capitão",
            "alto capitão",
            "capitão",
            "capitao",
            "mestre de armas",
            "mestre das armas"
        }
        officer_role_ids = {
            ROLE_ID_LORDE_COMANDANTE,
            ROLE_ID_GUARDA_REAL,
            ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL,
            ROLE_ID_CAPITAO,
            ROLE_ID_MESTRE_DE_ARMAS
        }

        user_role_ids = {r.id for r in interaction.user.roles}
        if officer_role_ids.intersection(user_role_ids):
            return True

        user_role_names = {r.name.lower() for r in interaction.user.roles}
        if officer_role_names.intersection(user_role_names):
            return True

        settings = await db.get_guild_settings(interaction.guild_id) or {}
        role_capitao_id = settings.get("role_capitao_id")
        if role_capitao_id:
            role_capitao = interaction.guild.get_role(role_capitao_id)
            if role_capitao and role_capitao in interaction.user.roles:
                return True

        return interaction.user.guild_permissions.manage_roles

    # ----------------------------------------------------
    # TAREFA EM BACKGROUND: ATUALIZAÇÃO DO PAINEL A CADA 2 MINUTOS
    # ----------------------------------------------------
    @tasks.loop(minutes=2)
    async def update_fixed_hierarchy_panels_loop(self):
        """Atualiza automaticamente os painéis fixos de hierarquia e quartel a cada 2 minutos."""
        try:
            # 1. Painéis de Hierarquia
            panels = await db.get_guard_hierarchy_panels()
            if panels:
                for p in panels:
                    guild = self.bot.get_guild(p["guild_id"])
                    if not guild:
                        continue
                    channel = guild.get_channel(p["guard_hierarchy_channel_id"])
                    if not channel:
                        continue
                    try:
                        message = await channel.fetch_message(p["guard_hierarchy_message_id"])
                        if message:
                            new_embed = await generate_hierarchy_embed(guild)
                            view = GuardHierarchyPanelView()
                            await message.edit(embed=new_embed, view=view)
                    except Exception:
                        pass

            # 2. Painéis do Quartel (Fortalezas)
            b_panels = await db.get_guard_barracks_panels()
            if b_panels:
                for bp in b_panels:
                    guild = self.bot.get_guild(bp["guild_id"])
                    if not guild:
                        continue
                    channel = guild.get_channel(bp["guard_barracks_channel_id"])
                    if not channel:
                        continue
                    try:
                        message = await channel.fetch_message(bp["guard_barracks_message_id"])
                        if message:
                            new_embed = await generate_barracks_embed(guild)
                            view = BarracksPanelView()
                            await message.edit(embed=new_embed, view=view)
                    except Exception:
                        pass

            # 3. Painéis de Relatórios Militares (Prisões, Procurados, Decretos)
            r_panels = await db.get_guard_reports_panels()
            if r_panels:
                for rp in r_panels:
                    guild = self.bot.get_guild(rp["guild_id"])
                    if not guild:
                        continue
                    channel = guild.get_channel(rp["guard_reports_channel_id"])
                    if not channel:
                        continue
                    try:
                        message = await channel.fetch_message(rp["guard_reports_message_id"])
                        if message:
                            new_embed = await generate_guard_reports_embed(guild)
                            view = GuardReportsPanelView()
                            await message.edit(embed=new_embed, view=view)
                    except Exception:
                        pass
        except Exception as e:
            print(f"[Aviso] Erro no loop de atualização de painéis militares: {e}")

    @update_fixed_hierarchy_panels_loop.before_loop
    async def before_hierarchy_loop(self):
        await self.bot.wait_until_ready()

    # ----------------------------------------------------
    # TAREFA EM BACKGROUND: ALERTA NO PV DOS OFICIAIS
    # ----------------------------------------------------
    @tasks.loop(minutes=30)
    async def check_recruits_promotion_loop(self):
        """Verifica se recrutas completaram 1 semana (7 dias) de provação e avisa os Oficiais no PV."""
        try:
            eligible_recruits = await db.get_guards_eligible_for_promotion(days=7)
            if not eligible_recruits:
                return

            for recruit_data in eligible_recruits:
                guild = self.bot.get_guild(recruit_data["guild_id"])
                if not guild:
                    continue

                recruit_member = guild.get_member(recruit_data["user_id"])
                if not recruit_member:
                    continue

                officers = await self._get_captains_and_commanders(guild)
                if not officers:
                    continue

                days = recruit_data.get("days_in_service", 7)
                joined_str = str(recruit_data.get("joined_at", ""))[:10]
                char_name = recruit_data.get("char_name", recruit_member.display_name)

                embed = clan_embed(
                    "⚔️ COMUNICADO DA GUARDA: Recruta Apto para Promoção!",
                    f"Saudações, Oficial da Guarnição!\n\n"
                    f"O recruta {recruit_member.mention} (`{char_name}`) completou **{days} dias (1 semana)** de provação e serviço na **Guarda de Riften**!\n\n"
                    f"📅 **Data de Alistamento:** `{joined_str}`\n"
                    f"⏱️ **Tempo de Provação:** `{days} dias de guarda`\n"
                    f"🎖️ **Patente Atual:** `Recruta`\n"
                    f"📈 **Próxima Patente:** 🛡️ `Guarda` *(Soldado Veterano Juramentado)*\n\n"
                    f"📜 *\"Muralhas não recuam. Riften forja lendas.\"*\n\n"
                    f"👉 **Para efetivar a promoção militar, use:**\n"
                    f"`/guarda_promover membro:{recruit_member.name}`"
                )
                embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1069/1069189.png")
                if recruit_member.display_avatar:
                    embed.set_footer(text=f"Soldado: {char_name}", icon_url=recruit_member.display_avatar.url)

                for officer in officers:
                    try:
                        await officer.send(embed=embed)
                    except discord.HTTPException:
                        pass

                await db.mark_promotion_notified(recruit_data["user_id"], recruit_data["guild_id"])

        except Exception as e:
            print(f"[Aviso] Erro na tarefa de verificação de recrutas: {e}")

    @check_recruits_promotion_loop.before_loop
    async def before_recruit_loop(self):
        await self.bot.wait_until_ready()

    # ----------------------------------------------------
    # COMANDO: PUBLICAR PAINEL FIXO DA HIERARQUIA NO CANAL
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_hierarquia_fixo",
        description="[Admin/Capitão] Publica o Painel Fixo de Hierarquia que se auto-atualiza a cada 2 minutos!"
    )
    @app_commands.describe(canal="Canal onde o painel fixo de hierarquia militar será postado")
    async def painel_hierarquia_fixo(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        await interaction.response.defer(ephemeral=True)

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Oficiais Superiores podem fixar o painel."),
                ephemeral=True
            )

        target_channel = canal or interaction.channel
        embed = await generate_hierarchy_embed(interaction.guild)
        view = GuardHierarchyPanelView()

        try:
            msg = await target_channel.send(embed=embed, view=view)
            await db.set_guard_hierarchy_panel(interaction.guild_id, target_channel.id, msg.id)

            await interaction.followup.send(
                embed=success_embed(
                    "Painel Fixo de Hierarquia Publicado! 🏰",
                    f"✅ O painel oficial da Guarda de Riften foi postado em {target_channel.mention}!\n\n"
                    f"⏱️ **Ciclo de Atualização:** Automático a cada **2 minutos**.\n"
                    f"🔄 Os membros também podem clicar em **Atualizar Agora** a qualquer momento."
                ),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", f"O bot não possui permissão para enviar mensagens em {target_channel.mention}."),
                ephemeral=True
            )

    # ----------------------------------------------------
    # COMANDO: PUBLICAR PAINEL DO QUARTEL (DIVISÃO DE FORTALEZAS)
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_quartel",
        description="[Admin/Capitão] Publica o Painel Oficial do Quartel com a divisão dos guardas por Fortaleza."
    )
    @app_commands.describe(canal="Canal onde o painel do quartel militar será fixado")
    async def painel_quartel(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        await interaction.response.defer(ephemeral=True)

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Oficiais Superiores podem fixar o painel do quartel."),
                ephemeral=True
            )

        target_channel = canal or interaction.channel
        embed = await generate_barracks_embed(interaction.guild)
        view = BarracksPanelView()

        try:
            msg = await target_channel.send(embed=embed, view=view)
            await db.set_guard_barracks_panel(interaction.guild_id, target_channel.id, msg.id)

            await interaction.followup.send(
                embed=success_embed(
                    "Painel do Quartel Publicado! 🏰",
                    f"✅ O painel de divisão militar da **Fortaleza GreenWell** e **Fortaleza Mistveil** foi postado em {target_channel.mention}!\n\n"
                    f"⏱️ **Ciclo de Atualização:** Automático a cada **2 minutos**.\n"
                    f"🔄 Membros e oficiais podem usar os botões interativos para visualizar e gerenciar o contingente."
                ),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", f"O bot não possui permissão para enviar mensagens em {target_channel.mention}."),
                ephemeral=True
            )

    # ----------------------------------------------------
    # COMANDO: PUBLICAR PAINEL DE RELATÓRIOS (PRISÕES, PROCURADOS & DECRETOS)
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_relatorios",
        description="[Admin/Capitão] Publica o Painel Oficial de Relatórios (Prisões, Procurados e Decretos)."
    )
    @app_commands.describe(canal="Canal onde o painel de relatórios da guarda será fixado")
    async def painel_relatorios(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        await interaction.response.defer(ephemeral=True)

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Oficiais Superiores podem fixar o painel de relatórios."),
                ephemeral=True
            )

        target_channel = canal or interaction.channel
        embed = await generate_guard_reports_embed(interaction.guild)
        view = GuardReportsPanelView()

        try:
            msg = await target_channel.send(embed=embed, view=view)
            await db.set_guard_reports_panel(interaction.guild_id, target_channel.id, msg.id)

            await interaction.followup.send(
                embed=success_embed(
                    "Painel de Relatórios Publicado! 📋",
                    f"✅ O Painel Oficial de **Prisões, Procurados e Decretos** foi fixado em {target_channel.mention}!\n\n"
                    f"⏱️ **Ciclo de Atualização:** Automático e em tempo real via botões interativos.\n"
                    f"🔒 **Funcionalidades:** Registro de Prisões, Mural de Procurados e Emissão de Decretos."
                ),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", f"O bot não possui permissão para enviar mensagens em {target_channel.mention}."),
                ephemeral=True
            )

    # ----------------------------------------------------
    # COMANDO: ALOCAR / TRANSFERIR GUARDA DE FORTALEZA
    # ----------------------------------------------------
    @app_commands.command(
        name="guarda_alocar_fortaleza",
        description="[Oficial] Aloca ou transfere um guarda para a Fortaleza GreenWell ou Fortaleza Mistveil."
    )
    @app_commands.describe(
        membro="Soldado a ser alocado",
        fortaleza="Fortaleza de destino da guarnição"
    )
    @app_commands.choices(
        fortaleza=[
            app_commands.Choice(name="🌲 Fortaleza GreenWell (Fronteiras & Caça)", value="Fortaleza GreenWell"),
            app_commands.Choice(name="🌫️ Fortaleza Mistveil (Bastião Central & Trono)", value="Fortaleza Mistveil")
        ]
    )
    async def guarda_alocar_fortaleza(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        fortaleza: app_commands.Choice[str]
    ):
        await interaction.response.defer(ephemeral=False)

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Oficiais Superiores podem alocar soldados em fortalezas."),
                ephemeral=True
            )

        guild = interaction.guild
        role_gw, role_mv = await get_or_create_fortress_roles(guild)

        target_role = role_gw if fortaleza.value == FORTRESS_GREENWELL else role_mv
        other_role = role_mv if fortaleza.value == FORTRESS_GREENWELL else role_gw
        f_emoji = FORTRESS_EMOJIS.get(fortaleza.value, "🏰")

        try:
            if other_role and other_role in membro.roles:
                await membro.remove_roles(other_role, reason=f"Transferência para {fortaleza.value}")
            if target_role and target_role not in membro.roles:
                await membro.add_roles(target_role, reason=f"Alocado na {fortaleza.value} por {interaction.user.name}")
        except discord.Forbidden:
            return await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para gerenciar os cargos deste soldado."),
                ephemeral=True
            )

        embed = success_embed(
            "⚔️ Soldado Alocado com Sucesso!",
            f"🎖️ **Soldado:** {membro.mention} (`{membro.display_name}`)\n"
            f"{f_emoji} **Guarnição:** **{fortaleza.value}**\n"
            f"🛡️ **Tag Oficial:** {target_role.mention if target_role else '`Configurada`'}\n"
            f"👑 **Oficial Responsável:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)
        await self._refresh_guild_panel(guild)

    # ----------------------------------------------------
    # CRIAÇÃO AUTOMÁTICA DOS CARGOS OFICIAIS
    # ----------------------------------------------------
    @app_commands.command(
        name="criar_cargos_guarda",
        description="[Admin] Cria automaticamente no Discord todos os cargos oficiais da Hierarquia da Guarda de Riften."
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def criar_cargos_guarda(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        created = []
        already_exists = []

        for rank in GUARD_RANKS:
            existing = discord.utils.get(guild.roles, name=rank["name"])
            if existing:
                already_exists.append(rank["name"])
            else:
                try:
                    role = await guild.create_role(
                        name=rank["name"],
                        color=rank["color"],
                        hoist=True,
                        reason="Criação da Hierarquia Oficial da Guarda de Riften"
                    )
                    created.append(role.name)
                except discord.Forbidden:
                    return await interaction.followup.send(
                        embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para criar cargos no servidor."),
                        ephemeral=True
                    )

        desc = []
        if created:
            desc.append(f"✅ **Cargos Oficiais Criados ({len(created)}):**\n" + "\n".join(f"• `{c}`" for c in created))
        if already_exists:
            desc.append(f"ℹ️ **Já Existiam ({len(already_exists)}):**\n" + ", ".join(f"`{c}`" for c in already_exists))

        desc.append(
            "\n📜 **Estrutura Hierárquica Oficial:**\n"
            "👑 **I. ALTO COMANDO:** `Lorde Comandante`\n"
            "🛡️ **II. COMANDANTES DE DIVISÃO:** `Comandante da Guarda Real` | `Comandante`\n"
            "⚜️ **III. CORPO DE OFICIAIS:** `Alto-Capitão` | `Capitão` | `Mestre de Armas`\n"
            "🛡️ **IV. TROPA & RECRUTAMENTO:** `Guarda` | `Recruta`"
        )

        embed = success_embed("Hierarquia Oficial da Guarda Configurada!", "\n\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    # ----------------------------------------------------
    # QUADRO GERAL DA GUARDA (HIERARQUIA & DIVISÕES)
    # ----------------------------------------------------
    @app_commands.command(
        name="guarda_hierarquia",
        description="Exibe o Quadro Oficial da Guarda de Riften dividido por Comandos e Divisões."
    )
    async def guarda_hierarquia(self, interaction: discord.Interaction):
        await interaction.response.defer()
        embed = await generate_hierarchy_embed(interaction.guild)
        view = GuardHierarchyPanelView()
        await interaction.followup.send(embed=embed, view=view)

    # ----------------------------------------------------
    # PROMOÇÃO E REBAIXAMENTO MILITAR
    # ----------------------------------------------------
    @app_commands.command(
        name="guarda_promover",
        description="[Oficial] Promove um soldado para a próxima patente oficial da Guarda de Riften."
    )
    @app_commands.describe(membro="Soldado a ser promovido")
    async def guarda_promover(self, interaction: discord.Interaction, membro: discord.Member):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas **Oficiais, Comandantes** ou Administradores podem promover soldados!"),
                ephemeral=True
            )

        member_data = await db.get_clan_member(membro.id, interaction.guild_id)
        if not member_data:
            return await interaction.followup.send(
                embed=warning_embed("Não Registrado", f"{membro.mention} não possui cadastro na Guarda. Registre-o com `/cla_registrar` ou aprove o alistamento."),
                ephemeral=True
            )

        cur_rank = member_data["rank_name"]
        cur_info = get_guard_rank_info(cur_rank)
        cur_tier = cur_info["tier"]

        if cur_tier >= len(GUARD_RANKS):
            return await interaction.followup.send(
                embed=warning_embed("Posto Supremo", f"{membro.mention} já ocupa a autoridade máxima de 👑 **{cur_info['name']}**!"),
                ephemeral=True
            )

        next_rank = GUARD_RANKS[cur_tier]
        tempo_servico = format_service_time(member_data.get("joined_at"))

        await db.set_clan_rank(membro.id, interaction.guild_id, next_rank["name"])
        await sync_guard_rank_role(interaction.guild, membro, next_rank["name"])

        try:
            char_name = member_data.get("char_name", membro.display_name)
            new_nick = char_name
            await membro.edit(nick=new_nick[:32], reason=f"Promoção oficial por {interaction.user.name}")
        except discord.Forbidden:
            pass

        embed = success_embed(
            "🎉 Promoção Militar Decretada!",
            f"🎖️ **Soldado:** {membro.mention} (`{member_data['char_name']}`)\n"
            f"⏱️ **Tempo de Guarda:** `{tempo_servico}`\n"
            f"📈 **Evolução:** {cur_info['emoji']} `{cur_info['name']}` ➔ {next_rank['emoji']} **{next_rank['name']}**\n"
            f"🏛️ **Divisão:** `{next_rank['division']}`\n"
            f"💰 **Soldo Base:** `{next_rank['soldo']:,} moedas`\n"
            f"👑 **Promovido por:** {interaction.user.mention}\n\n"
            f"📜 **Missão:** *{next_rank['desc']}*"
        )
        await interaction.followup.send(embed=embed)
        await self._refresh_guild_panel(interaction.guild)

    @app_commands.command(
        name="guarda_rebaixar",
        description="[Oficial] Aplica rebaixamento disciplinar de patente na Guarda de Riften."
    )
    @app_commands.describe(membro="Soldado a ser rebaixado", motivo="Motivo do rebaixamento / infração disciplinar")
    async def guarda_rebaixar(self, interaction: discord.Interaction, membro: discord.Member, motivo: str = "Decisão do Comando"):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas **Oficiais, Comandantes** ou Administradores podem aplicar rebaixamento militar!"),
                ephemeral=True
            )

        member_data = await db.get_clan_member(membro.id, interaction.guild_id)
        if not member_data:
            return await interaction.followup.send(
                embed=warning_embed("Não Encontrado", f"{membro.mention} não possui cadastro militar ativo."),
                ephemeral=True
            )

        cur_rank = member_data["rank_name"]
        cur_info = get_guard_rank_info(cur_rank)
        cur_tier = cur_info["tier"]

        if cur_tier <= 1:
            return await interaction.followup.send(
                embed=warning_embed("Patente Mínima", f"{membro.mention} já está no posto inicial de 🗡️ **{cur_info['name']}**."),
                ephemeral=True
            )

        prev_rank = GUARD_RANKS[cur_tier - 2]

        await db.set_clan_rank(membro.id, interaction.guild_id, prev_rank["name"])
        await sync_guard_rank_role(interaction.guild, membro, prev_rank["name"])

        embed = warning_embed(
            "🔻 Rebaixamento Disciplinar Aplicado",
            f"🎖️ **Soldado:** {membro.mention} (`{member_data['char_name']}`)\n"
            f"📉 **Rebaixamento:** {cur_info['emoji']} `{cur_info['name']}` ➔ {prev_rank['emoji']} **{prev_rank['name']}**\n"
            f"📜 **Motivo:** *{motivo}*\n"
            f"👑 **Oficial:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)
        await self._refresh_guild_panel(interaction.guild)

    @app_commands.command(
        name="guarda_definir_patente",
        description="[Oficial] Atribui diretamente qualquer patente da Hierarquia Oficial da Guarda."
    )
    @app_commands.describe(
        membro="Soldado a receber a patente",
        patente="Patente oficial a ser definida"
    )
    @app_commands.choices(
        patente=[
            app_commands.Choice(name="🗡️ Recruta (Tropa & Recrutamento)", value="Recruta"),
            app_commands.Choice(name="🛡️ Guarda (Tropa & Recrutamento)", value="Guarda"),
            app_commands.Choice(name="🪖 Mestre de Armas (Corpo de Oficiais)", value="Mestre de Armas"),
            app_commands.Choice(name="⚔️ Capitão (Corpo de Oficiais)", value="Capitão"),
            app_commands.Choice(name="⚜️ Alto-Capitão (Corpo de Oficiais)", value="Alto-Capitão"),
            app_commands.Choice(name="🐺 Comandante", value="Comandante"),
            app_commands.Choice(name="🛡️ Comandante da Guarda Real", value="Comandante da Guarda Real"),
            app_commands.Choice(name="👑 Lorde Comandante (Alto Comando)", value="Lorde Comandante"),
        ]
    )
    async def guarda_definir_patente(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        patente: app_commands.Choice[str]
    ):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas **Oficiais Superiores** ou Administradores podem definir patentes!"),
                ephemeral=True
            )

        member_data = await db.get_clan_member(membro.id, interaction.guild_id)
        char_name = member_data["char_name"] if member_data else membro.display_name

        await db.register_or_update_clan_member(
            user_id=membro.id,
            guild_id=interaction.guild_id,
            char_name=char_name,
            rank_name=patente.value,
            notes="Patente definida pelo Comando Militar"
        )

        await sync_guard_rank_role(interaction.guild, membro, patente.value)
        rank_info = get_guard_rank_info(patente.value)

        embed = success_embed(
            "Patente Militar Oficial Definida!",
            f"🎖️ **Soldado:** {membro.mention} (`{char_name}`)\n"
            f"⚜️ **Patente:** {rank_info['emoji']} **{patente.value}**\n"
            f"🏛️ **Divisão:** `{rank_info['division']}`\n"
            f"💰 **Soldo Previsto:** `{rank_info['soldo']:,} moedas`\n"
            f"👑 **Atribuído por:** {interaction.user.mention}\n\n"
            f"💾 *Registrado diretamente no banco e sincronizado na hierarquia oficial.*"
        )
        await interaction.followup.send(embed=embed)
        await self._refresh_guild_panel(interaction.guild)

    # ----------------------------------------------------
    # TABELA DE SOLDOS & LEMBRETES NO PV
    # ----------------------------------------------------
    @app_commands.command(
        name="tabela_soldos",
        description="Exibe a Tabela Oficial de Soldos Militares de Riften por Patente."
    )
    async def tabela_soldos(self, interaction: discord.Interaction):
        await interaction.response.defer()

        embed = clan_embed(
            "💰 Tabela Oficial de Soldos Militares — Riften",
            "Remuneração estipulada pela Caserna e pelo Alto Comando para as forças militares de Riften:\n───────────────────────────"
        )

        current_division = ""
        for r in reversed(GUARD_RANKS):
            if r["division"] != current_division:
                current_division = r["division"]
                embed.add_field(name=f"🏛️ {current_division}", value="──────────────", inline=False)

            embed.add_field(
                name=f"{r['emoji']} {r['name']}",
                value=f"💵 **Soldo:** `{r['soldo']:,} moedas`\n📝 *{r['desc']}*",
                inline=True
            )

        embed.set_footer(text="Caserna de Riften • \"Muralhas não recuam\"")
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="pagamento_total",
        description="Calcula o valor total do pagamento/soldos a ser pago para a Guarda de Riften."
    )
    async def pagamento_total(self, interaction: discord.Interaction):
        """Calcula e exibe a soma total dos soldos devidos à Guarda por patente e efetivo ativo."""
        await interaction.response.defer()

        guild = interaction.guild
        if not guild:
            return await interaction.followup.send(
                embed=error_embed("Erro", "Este comando só pode ser executado dentro de um servidor."),
                ephemeral=True
            )

        all_guards = await get_all_guild_guards(guild)
        if not all_guards:
            return await interaction.followup.send(
                embed=warning_embed(
                    "Guarnição Vazia",
                    "Nenhum guarda ou oficial juramentado foi localizado registrado no servidor."
                )
            )

        # Agrupa por patente oficial
        rank_groups: Dict[str, List[Dict]] = {r["name"]: [] for r in reversed(GUARD_RANKS)}
        for g_id, g_data in all_guards.items():
            r_name = g_data["rank_name"]
            if r_name in rank_groups:
                rank_groups[r_name].append(g_data)

        total_efetivo = len(all_guards)
        total_folha = 0

        # Busca saldo do cofre real para verificação
        vault = await db.get_treasury_vault(interaction.guild_id)
        cofre_saldo = vault.get("balance", 0) if vault else 0

        embed = clan_embed(
            "💰 Folha de Pagamento Total — Guarda de Riften",
            f"Demonstrativo orçamentário completo da remuneração militar da Caserna:\n"
            f"───────────────────────────────────────────\n"
            f"👥 **Efetivo Total da Guarda:** `{total_efetivo}` combatente(s)\n"
        )

        current_division = ""
        for r in reversed(GUARD_RANKS):
            members_in_rank = rank_groups.get(r["name"], [])
            count = len(members_in_rank)
            soldo = r["soldo"]
            subtotal = count * soldo
            total_folha += subtotal

            if r["division"] != current_division:
                current_division = r["division"]
                embed.add_field(name=f"🏛️ {current_division}", value="──────────────", inline=False)

            if count > 0:
                names = [m["char_name"] for m in members_in_rank]
                names_str = ", ".join(names[:4])
                if len(names) > 4:
                    names_str += f" e +{len(names)-4}"
                member_desc = f" ({names_str})"
            else:
                member_desc = " *(Nenhum)*"

            embed.add_field(
                name=f"{r['emoji']} {r['name']} ({count})",
                value=(
                    f"💵 Soldo: `{soldo:,} moedas`\n"
                    f"💳 Subtotal: **`{subtotal:,}`** moedas\n"
                    f"🛡️ Membros:{member_desc}"
                ),
                inline=True
            )

        # Status do Cofre
        if cofre_saldo >= total_folha:
            status_cofre = "✅ **Cofre Real:** Saldo suficiente para cobrir a folha!"
        else:
            deficit = total_folha - cofre_saldo
            status_cofre = f"⚠️ **Cofre Real:** Saldo insuficiente! Faltam `{deficit:,}` moedas."

        embed.add_field(
            name="📊 Resumo Financeiro & Orçamento",
            value=(
                f"💰 **Total Geral da Folha:** `💎 {total_folha:,} Moedas de Ouro`\n"
                f"🏦 **Saldo Atual do Cofre:** `{cofre_saldo:,} Moedas de Ouro`\n"
                f"{status_cofre}\n"
                f"───────────────────────────────────────────\n"
                f"👉 *Para emitir os pagamentos automaticamente:* `/pagar_folha_patentes`"
            ),
            inline=False
        )

        embed.set_footer(text=f"Caserna de Riften • Solicitado por {interaction.user.display_name}")
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="guarda_lembrete_soldos",
        description="[Oficial] Envia lembrete no PV dos Capitães para pagar os soldos da Guarda."
    )
    async def guarda_lembrete_soldos(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Oficiais ou Administradores podem disparar o alerta."),
                ephemeral=True
            )

        guild = interaction.guild
        officers = await self._get_captains_and_commanders(guild)
        members = await db.get_all_clan_members(guild.id)
        guard_count = len([m for m in members if any(r["name"].lower() in m.get("rank_name", "").lower() for r in GUARD_RANKS)])

        total_estimado = sum(get_guard_rank_info(m.get("rank_name", ""))["soldo"] for m in members if any(r["name"].lower() in m.get("rank_name", "").lower() for r in GUARD_RANKS))

        embed = clan_embed(
            "💰 LEMBRETE DE TESOURARIA: Folha de Soldos da Guarda",
            f"Saudações, Oficial!\n\n"
            f"Lembrete para efetuar o pagamento regular dos soldos da **Guarda de Riften**.\n\n"
            f"👥 **Efetivo Militar Ativo:** `{guard_count}` soldados juramentados\n"
            f"💰 **Total Estimado da Folha:** `{total_estimado:,} Moedas de Ouro`\n\n"
            f"👉 **Comando para pagar todos por patente:**\n"
            f"`/pagar_folha_patentes`"
        )
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/2953/2953363.png")

        sent_count = 0
        for o in officers:
            try:
                await o.send(embed=embed)
                sent_count += 1
            except discord.HTTPException:
                pass

        await interaction.followup.send(
            embed=success_embed(
                "Lembretes de Soldo Enviados!",
                f"Foram enviadas notificações no PV de **{sent_count} Oficial(is) / Capitão(ães)** da guarnição."
            ),
            ephemeral=True
        )

    @app_commands.command(
        name="pagar_folha_patentes",
        description="[Oficial] Paga automaticamente o soldo oficial de cada soldado de acordo com sua patente!"
    )
    @app_commands.describe(motivo="Motivo ou período do pagamento (ex: Soldo Semanal da Guarnição)")
    async def pagar_folha_patentes(self, interaction: discord.Interaction, motivo: str = "Soldo Militar Oficial"):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas **Oficiais Superiores** ou Administradores podem emitir a folha de soldos!"),
                ephemeral=True
            )

        members = await db.get_all_clan_members(interaction.guild_id)
        if not members:
            return await interaction.followup.send(
                embed=warning_embed("Sem Guardas", "Nenhum membro registrado na hierarquia do servidor."),
                ephemeral=True
            )

        total_pago = 0
        pagos_count = 0
        rank_breakdown = {}

        for m in members:
            rank_name = m.get("rank_name", "")
            rank_info = get_guard_rank_info(rank_name)
            soldo = rank_info["soldo"]

            if any(r["name"].lower() in rank_name.lower() for r in GUARD_RANKS):
                await db.add_guard_payment(
                    guild_id=interaction.guild_id,
                    guard_id=m["user_id"],
                    amount=soldo,
                    paid_by=interaction.user.id,
                    reason=f"{motivo} ({rank_info['name']})",
                    currency="Moedas de Ouro"
                )
                total_pago += soldo
                pagos_count += 1
                rank_breakdown[rank_info["name"]] = rank_breakdown.get(rank_info["name"], 0) + 1

        if pagos_count == 0:
            return await interaction.followup.send(
                embed=warning_embed("Nenhum Guarda Encontrado", "Nenhum soldado juramentado com patente foi localizado."),
                ephemeral=True
            )

        try:
            await db.add_treasury_transaction(
                guild_id=interaction.guild_id,
                trans_type="guard_salary",
                amount=total_pago,
                performed_by=interaction.user.id,
                description=f"Folha Militar da Guarda ({pagos_count} combatentes): {motivo}"
            )
        except Exception:
            pass

        lines = [f"• **{k}:** `{v}` soldado(s)" for k, v in rank_breakdown.items()]

        embed = success_embed(
            "Folha Militar da Guarda Concluída! 🏰",
            f"A remuneração oficial por patentes foi distribuída com sucesso pelos cofres da caserna!\n\n"
            f"👥 **Total de Combatentes Pagos:** `{pagos_count}`\n"
            f"💰 **Total Geral Desembolsado:** `{total_pago:,} Moedas de Ouro`\n"
            f"👑 **Emitido por:** {interaction.user.mention}\n"
            f"📜 **Motivo:** *{motivo}*\n\n"
            f"📊 **Detalhamento por Patente:**\n" + "\n".join(lines)
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="pagar_guarda", description="Emite o pagamento de soldo ou bônus para um guarda.")
    @app_commands.describe(
        guarda="Guarda que receberá o pagamento",
        valor="Quantidade de moedas/soldo",
        motivo="Motivo do pagamento (ex: Soldo Semanal, Patrulha Noturna, Bônus)",
        moeda="Nome da moeda (padrão: Moedas de Ouro)"
    )
    async def pagar_guarda(
        self,
        interaction: discord.Interaction,
        guarda: discord.Member,
        valor: int,
        motivo: str = "Soldo Regular",
        moeda: str = "Moedas de Ouro"
    ):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Oficiais da Guarda** ou Administradores podem emitir pagamentos de soldo!"),
                ephemeral=True
            )

        if valor <= 0:
            return await interaction.followup.send(
                embed=error_embed("Valor Inválido", "O valor do pagamento deve ser maior que zero."),
                ephemeral=True
            )

        payment_id = await db.add_guard_payment(
            guild_id=interaction.guild_id,
            guard_id=guarda.id,
            amount=valor,
            paid_by=interaction.user.id,
            reason=motivo,
            currency=moeda
        )

        total_acumulado = await db.get_guard_total_received(interaction.guild_id, guarda.id)

        receipt_embed = clan_embed(
            f"💰 Recibo de Soldo #{payment_id} - Guarda de Riften",
            f"Pagamento emitido com sucesso pelos cofres da Capitania!"
        )
        receipt_embed.add_field(name="🛡️ Guarda Beneficiário", value=guarda.mention, inline=True)
        receipt_embed.add_field(name="👑 Oficial Emissor", value=interaction.user.mention, inline=True)
        receipt_embed.add_field(name="💵 Valor do Soldo", value=f"**{valor:,}** {moeda}", inline=True)
        receipt_embed.add_field(name="📜 Motivo / Descrição", value=motivo, inline=True)
        receipt_embed.add_field(name="🏦 Total Histórico Recebido", value=f"**{total_acumulado:,}** {moeda}", inline=True)

        if guarda.display_avatar:
            receipt_embed.set_thumbnail(url=guarda.display_avatar.url)

        await interaction.followup.send(embed=receipt_embed)

    @app_commands.command(name="pagar_folha_guarda", description="Efetua o pagamento do soldo fixo em lote para todos os Guardas.")
    @app_commands.describe(
        valor_por_guarda="Valor que cada guarda receberá",
        motivo="Motivo do pagamento coletivo",
        moeda="Nome da moeda (padrão: Moedas de Ouro)"
    )
    async def pagar_folha_guarda(
        self,
        interaction: discord.Interaction,
        valor_por_guarda: int,
        motivo: str = "Folha de Pagamento Geral da Guarda",
        moeda: str = "Moedas de Ouro"
    ):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Oficiais da Guarda** ou Administradores podem pagar a folha geral!"),
                ephemeral=True
            )

        if valor_por_guarda <= 0:
            return await interaction.followup.send(
                embed=error_embed("Valor Inválido", "O valor por guarda deve ser maior que zero."),
                ephemeral=True
            )

        guild = interaction.guild
        settings = await db.get_guild_settings(guild.id) or {}
        role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
        role_guarda = guild.get_role(role_guarda_id) if role_guarda_id else None

        if not role_guarda:
            return await interaction.followup.send(
                embed=error_embed("Cargo Não Configurado", "O cargo de Guarda ainda não foi configurado com `/config_classes`."),
                ephemeral=True
            )

        guards = [m for m in role_guarda.members if not m.bot]

        if not guards:
            return await interaction.followup.send(
                embed=warning_embed("Nenhum Guarda Encontrado", f"Nenhum membro possui o cargo {role_guarda.mention} no momento."),
                ephemeral=True
            )

        total_pago = 0
        for g in guards:
            await db.add_guard_payment(
                guild_id=guild.id,
                guard_id=g.id,
                amount=valor_por_guarda,
                paid_by=interaction.user.id,
                reason=motivo,
                currency=moeda
            )
            total_pago += valor_por_guarda

        embed = success_embed(
            "Folha de Pagamento da Guarda Concluída! 🏰",
            f"O soldo foi distribuído com sucesso para toda a guarnição de Riften!\n\n"
            f"👥 **Total de Guardas Pagos:** `{len(guards)}`\n"
            f"💵 **Soldo Individual:** `{valor_por_guarda:,}` {moeda}\n"
            f"💰 **Total Geral Desembolsado:** `{total_pago:,}` {moeda}\n"
            f"📜 **Motivo:** {motivo}\n"
            f"👑 **Emitido por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="extrato_guarda", description="Exibe o histórico de pagamentos e tempo de guarda de um soldado.")
    @app_commands.describe(guarda="Guarda cujo extrato deseja consultar (padrão: você mesmo)")
    async def extrato_guarda(self, interaction: discord.Interaction, guarda: Optional[discord.Member] = None):
        await interaction.response.defer()
        target = guarda or interaction.user

        member_data = await db.get_clan_member(target.id, interaction.guild_id)
        tempo_servico = format_service_time(member_data.get("joined_at")) if member_data else "Não registrado"
        patente = member_data.get("rank_name", "Não alistado") if member_data else "Não alistado"

        payments = await db.get_guard_payments(interaction.guild_id, target.id)
        total = await db.get_guard_total_received(interaction.guild_id, target.id)
        curr = payments[0]["currency_name"] if payments else "Moedas de Ouro"

        embed = clan_embed(
            f"📜 Extrato Militar — {target.display_name}",
            f"Ficha de serviço e histórico financeiro na Guarda de Riften:\n\n"
            f"🎖️ **Patente:** `{patente}`\n"
            f"⏱️ **Tempo de Guarda:** `{tempo_servico}`\n"
            f"💰 **Total de Soldos Recebidos:** `{total:,} {curr}`\n"
            f"───────────────────────────"
        )
        if target.display_avatar:
            embed.set_thumbnail(url=target.display_avatar.url)

        if payments:
            lines = []
            for p in payments[:8]:
                data = str(p['created_at'])[:10]
                lines.append(f"• **+{p['amount']:,} {p['currency_name']}** — *{p['reason']}* ({data})")
            embed.add_field(name="📋 Últimos Pagamentos", value="\n".join(lines), inline=False)
        else:
            embed.add_field(name="📋 Últimos Pagamentos", value="*Nenhum pagamento registrado ainda.*", inline=False)

        await interaction.followup.send(embed=embed)

    @app_commands.command(name="folha_historico", description="Exibe o relatório geral dos últimos pagamentos efetuados na Guarda.")
    async def folha_historico(self, interaction: discord.Interaction):
        await interaction.response.defer()

        if not await self._check_commander_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Oficiais da Guarda** ou Administradores podem visualizar o histórico geral da folha."),
                ephemeral=True
            )

        history = await db.get_guild_payroll_history(interaction.guild_id, limit=15)

        if not history:
            return await interaction.followup.send(
                embed=clan_embed("Histórico da Guarda", "Nenhum pagamento registrado no servidor ainda."),
                ephemeral=True
            )

        embed = clan_embed(
            "🏰 Livro de Registros - Pagamentos da Guarda",
            "Últimos lançamentos de soldos efetuados pela Capitania:\n───────────────────────────"
        )

        lines = []
        for h in history:
            data = str(h['created_at'])[:10]
            lines.append(f"• <@{h['guard_id']}>: **+{h['amount']:,} {h['currency_name']}** (*{h['reason']}*) por <@{h['paid_by']}> [{data}]")

        embed.description += "\n" + "\n".join(lines)
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(GuardPayrollCog(bot))
