"""
Cog de Gestão de Profissões (Coleta & Artesanato) e Níveis de Maestria para o Bot Riften.
Níveis: Novato, Aprendiz, Adepto, Especialista, Mestre.
Inclui Ficha Profissional do Cidadão e Seletor Interativo de Níveis de Maestria.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List, Dict
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_CLAN, COLOR_WARNING


# Definições completas das Profissões conforme as imagens oficiais de Riften
GATHERING_PROFESSIONS = [
    {"name": "Minerador", "emoji": "⛏️", "desc": "Extração de minérios brutos e pedras preciosas"},
    {"name": "Pescador", "emoji": "🎣", "desc": "Pesca em lagos e rios para abastecer os cozinheiros"},
    {"name": "Artesão", "emoji": "🎨", "desc": "Coleta e confecção de matérias-primas artísticas"},
    {"name": "Caçador", "emoji": "🏹", "desc": "Caça de animais selvagens, peles e carnes"},
    {"name": "Herbalista", "emoji": "🌿", "desc": "Colheita de ervas raras, raízes e plantas alquímicas"},
    {"name": "Lenhador", "emoji": "🪓", "desc": "Corte de madeira e troncos para os carpinteiros"},
    {"name": "Fazendeiro", "emoji": "🌾", "desc": "Cultivo de grãos, colheita e produtos agrícolas"},
]

CRAFTING_PROFESSIONS = [
    {"name": "Ferreiro-Armeiro", "emoji": "🛡️", "desc": "Forja armaduras pesadas, escudos e proteções"},
    {"name": "Ferreiro-Armamentista", "emoji": "⚔️", "desc": "Forja espadas, machados, arcos e armas letais"},
    {"name": "Joalheiro", "emoji": "💍", "desc": "Lapidação de joias, amuletos e anéis mágicos"},
    {"name": "Alfaiate-Curtidor", "emoji": "🧵", "desc": "Trabalho em couro, tecidos nobres e vestes"},
    {"name": "Carpinteiro", "emoji": "🪵", "desc": "Móveis, fortificações de madeira e reparos"},
    {"name": "Cervejeiro", "emoji": "🍺", "desc": "Produção de hidromel, cervejas e bebidas de taverna"},
    {"name": "Cozinheiro", "emoji": "🍲", "desc": "Preparo de refeições nutritivas e banquetes"},
    {"name": "Alquimista", "emoji": "🧪", "desc": "Destilação de poções de cura, vigor e venenos"},
]

# Níveis de Maestria Profissional
PROFESSION_LEVELS = [
    {"name": "Novato", "emoji": "⚪", "rank": 1, "bar": "▰▱▱▱▱", "color": discord.Color.from_rgb(189, 195, 199)},
    {"name": "Aprendiz", "emoji": "🟢", "rank": 2, "bar": "▰▰▱▱▱", "color": discord.Color.from_rgb(46, 204, 113)},
    {"name": "Adepto", "emoji": "🔵", "rank": 3, "bar": "▰▰▰▱▱", "color": discord.Color.from_rgb(52, 152, 219)},
    {"name": "Especialista", "emoji": "🟣", "rank": 4, "bar": "▰▰▰▰▱", "color": discord.Color.from_rgb(155, 89, 182)},
    {"name": "Mestre", "emoji": "🟡", "rank": 5, "bar": "▰▰▰▰▰", "color": discord.Color.from_rgb(241, 196, 15)},
]

LEVEL_NAMES = [lvl["name"] for lvl in PROFESSION_LEVELS]


def get_level_info(level_name: str) -> Dict:
    """Retorna os dados visuais do nível de maestria."""
    for lvl in PROFESSION_LEVELS:
        if lvl["name"].lower() == (level_name or "").lower():
            return lvl
    return PROFESSION_LEVELS[0]


def get_profession_emoji(prof_name: str) -> str:
    """Retorna o emoji associado a uma profissão de coleta ou artesanato."""
    for p in GATHERING_PROFESSIONS + CRAFTING_PROFESSIONS:
        if p["name"].lower() == (prof_name or "").lower():
            return p["emoji"]
    return "⚒️"


async def sync_member_level_roles(guild: discord.Guild, member: discord.Member, highest_level: str):
    """Sincroniza os cargos de nível (Novato, Aprendiz, etc.) no Discord."""
    level_role_names = set(LEVEL_NAMES)
    
    # 1. Remove outros cargos de nível que o membro possua
    to_remove = [r for r in member.roles if r.name in level_role_names and r.name != highest_level]
    if to_remove:
        try:
            await member.remove_roles(*to_remove, reason="Atualização de nível de profissão")
        except discord.Forbidden:
            pass

    # 2. Adiciona o cargo do nível correto
    target_role = discord.utils.get(guild.roles, name=highest_level)
    if target_role and target_role not in member.roles:
        try:
            await member.add_roles(target_role, reason="Atribuição de nível de profissão")
        except discord.Forbidden:
            pass


async def build_character_sheet_embed(guild: discord.Guild, member: discord.Member) -> discord.Embed:
    """Gera o Embed rico da Ficha Profissional e Cidadã do membro."""
    prof_data = await db.get_member_professions(member.id, guild.id) or {}
    g_prof = prof_data.get("gathering_prof") or "Nenhuma declarada"
    g_lvl = prof_data.get("gathering_level") or "Novato"
    c_prof = prof_data.get("crafting_prof") or "Nenhuma declarada"
    c_lvl = prof_data.get("crafting_level") or "Novato"

    g_info = get_level_info(g_lvl)
    c_info = get_level_info(c_lvl)

    clan_data = await db.get_user_clan(member.id, guild.id)
    clan_name = clan_data["name"] if clan_data else "Nenhum (Independente)"

    # Empregos ativos em comércios
    jobs = await db.get_user_jobs(guild.id, member.id)
    jobs_text = []
    if jobs:
        for j in jobs:
            jobs_text.append(f"• **{j['shop_name']}** ({j['shop_category']}) — `{j['role_title']}` (💵 {j['wage_per_shift']:,} m/turno)")
    else:
        jobs_text.append("*Nenhum emprego em loja registrado.*")

    embed = clan_embed(
        f"📜 Ficha Profissional — {member.display_name}",
        f"Registro oficial de ofícios, especialidades e maestrias do cidadão em Riften:\n───────────────────────────"
    )

    embed.add_field(
        name="🌿 Profissão de Coleta",
        value=(
            f"**Ofício:** {get_profession_emoji(g_prof)} `{g_prof}`\n"
            f"**Maestria:** {g_info['emoji']} **{g_info['name']}** `{g_info['bar']}`"
        ),
        inline=True
    )

    embed.add_field(
        name="🔨 Profissão de Artesanato",
        value=(
            f"**Ofício:** {get_profession_emoji(c_prof)} `{c_prof}`\n"
            f"**Maestria:** {c_info['emoji']} **{c_info['name']}** `{c_info['bar']}`"
        ),
        inline=True
    )

    embed.add_field(
        name="🏛️ Casa Nobre / Clã",
        value=f"👑 `{clan_name}`",
        inline=False
    )

    embed.add_field(
        name="🏪 Empregos em Comércios de Riften",
        value="\n".join(jobs_text),
        inline=False
    )

    if member.display_avatar:
        embed.set_thumbnail(url=member.display_avatar.url)

    embed.set_footer(text="Riften • Livro Oficial de Mestres & Artesãos")
    return embed


# ==============================================================================
# SELECT MENUS & INTERACTIVE VIEWS
# ==============================================================================
class GatheringSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label=p["name"],
                value=p["name"],
                emoji=p["emoji"],
                description=p["desc"][:50]
            )
            for p in GATHERING_PROFESSIONS
        ]
        super().__init__(
            placeholder="🌿 Escolha sua Profissão de Coleta...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="prof_select:gathering",
            row=0
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        selected_prof = self.values[0]
        guild = interaction.guild
        member = interaction.user

        await db.set_member_profession(member.id, guild.id, "gathering", selected_prof)
        prof_data = await db.get_member_professions(member.id, guild.id) or {}
        g_level = prof_data.get("gathering_level", "Novato")

        gathering_names = [p["name"] for p in GATHERING_PROFESSIONS]
        for r in member.roles:
            if r.name in gathering_names and r.name != selected_prof:
                try:
                    await member.remove_roles(r, reason="Troca de profissão de coleta")
                except discord.Forbidden:
                    pass

        target_role = discord.utils.get(guild.roles, name=selected_prof)
        role_added = False
        if target_role:
            try:
                await member.add_roles(target_role, reason="Seleção de profissão de coleta")
                role_added = True
            except discord.Forbidden:
                pass

        lvl_info = get_level_info(g_level)
        await sync_member_level_roles(guild, member, lvl_info["name"])

        embed = success_embed(
            "Profissão de Coleta Definida!",
            f"👤 **Membro:** {member.mention}\n"
            f"🌿 **Nova Profissão de Coleta:** `{selected_prof}`\n"
            f"⭐ **Nível Atual:** {lvl_info['emoji']} **{lvl_info['name']}** `{lvl_info['bar']}`\n"
            f"🎖️ **Cargo Discord:** {target_role.mention if role_added else '*Cargo não criado no servidor*'}\n\n"
            f"📦 *Suas coletas agora podem ser negociadas com os comerciantes de Riften!*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class CraftingSelect(discord.ui.Select):
    def __init__(self):
        options = [
            discord.SelectOption(
                label=p["name"],
                value=p["name"],
                emoji=p["emoji"],
                description=p["desc"][:50]
            )
            for p in CRAFTING_PROFESSIONS
        ]
        super().__init__(
            placeholder="🔨 Escolha sua Profissão de Artesanato (Comerciante)...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="prof_select:crafting",
            row=1
        )

    async def callback(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        selected_prof = self.values[0]
        guild = interaction.guild
        member = interaction.user

        await db.set_member_profession(member.id, guild.id, "crafting", selected_prof)
        prof_data = await db.get_member_professions(member.id, guild.id) or {}
        c_level = prof_data.get("crafting_level", "Novato")

        crafting_names = [p["name"] for p in CRAFTING_PROFESSIONS]
        for r in member.roles:
            if r.name in crafting_names and r.name != selected_prof:
                try:
                    await member.remove_roles(r, reason="Troca de profissão de artesanato")
                except discord.Forbidden:
                    pass

        target_role = discord.utils.get(guild.roles, name=selected_prof)
        role_added = False
        if target_role:
            try:
                await member.add_roles(target_role, reason="Seleção de profissão de artesanato")
                role_added = True
            except discord.Forbidden:
                pass

        lvl_info = get_level_info(c_level)
        await sync_member_level_roles(guild, member, lvl_info["name"])

        embed = success_embed(
            "Profissão de Artesanato Definida!",
            f"👤 **Comerciante / Artesão:** {member.mention}\n"
            f"🔨 **Especialidade:** `{selected_prof}`\n"
            f"⭐ **Nível Atual:** {lvl_info['emoji']} **{lvl_info['name']}** `{lvl_info['bar']}`\n"
            f"🎖️ **Cargo Discord:** {target_role.mention if role_added else '*Cargo não criado no servidor*'}\n\n"
            f"💰 *Compre matérias-primas dos coletores e venda seus itens manufaturados no mercado!*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class LevelSelectionView(discord.ui.View):
    """View para selecionar o grau de maestria profissional."""
    def __init__(self, user_id: int):
        super().__init__(timeout=60)
        self.user_id = user_id

        options = [
            discord.SelectOption(
                label=lvl["name"],
                value=lvl["name"],
                emoji=lvl["emoji"],
                description=f"Grau {lvl['rank']} de Maestria • Barra: {lvl['bar']}"
            )
            for lvl in PROFESSION_LEVELS
        ]

        select = discord.ui.Select(
            placeholder="⭐ Escolha seu Nível de Maestria...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="prof_level_select"
        )
        select.callback = self.level_selected
        self.add_item(select)

    async def level_selected(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            await interaction.response.defer(ephemeral=True)

        selected_level = interaction.data["values"][0]
        guild = interaction.guild
        member = interaction.user

        await db.set_member_both_levels(member.id, guild.id, selected_level)
        await sync_member_level_roles(guild, member, selected_level)

        lvl_info = get_level_info(selected_level)

        embed = success_embed(
            "Nível de Maestria Atualizado! ⭐",
            f"👤 **Cidadão:** {member.mention}\n"
            f"🏆 **Novo Grau de Maestria:** {lvl_info['emoji']} **{selected_level}**\n"
            f"📊 **Progresso:** `{lvl_info['bar']}` (Nível {lvl_info['rank']}/5)\n"
            f"🎖️ **Cargo:** O cargo `{selected_level}` foi atribuído ao seu perfil no Discord!\n\n"
            f"✨ *Sua reputação e valor de mão de obra em Riften aumentaram!*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class ProfessionsPanelView(discord.ui.View):
    """View persistente do painel central de Registro de Profissões."""
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(GatheringSelect())
        self.add_item(CraftingSelect())

    @discord.ui.button(
        label="Minha Ficha",
        style=discord.ButtonStyle.primary,
        emoji="📜",
        custom_id="prof_panel:my_sheet",
        row=2
    )
    async def my_sheet_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass
        embed = await build_character_sheet_embed(interaction.guild, interaction.user)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="Definir Meu Nível",
        style=discord.ButtonStyle.secondary,
        emoji="⭐",
        custom_id="prof_panel:set_level",
        row=2
    )
    async def set_level_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        view = LevelSelectionView(user_id=interaction.user.id)
        embed = clan_embed(
            "⭐ Definir Grau de Maestria Profissional",
            "Selecione no menu abaixo o seu grau de especialização técnica:\n\n"
            "⚪ **Novato:** Iniciante na profissão (Nível 1)\n"
            "🟢 **Aprendiz:** Já domina o básico do ofício (Nível 2)\n"
            "🔵 **Adepto:** Profissional habilitado e constante (Nível 3)\n"
            "🟣 **Especialista:** Alta habilidade e peças refinadas (Nível 4)\n"
            "🟡 **Mestre:** Autoridade máxima na arte e manufatura (Nível 5)"
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)


class ProfessionsCog(commands.Cog, name="Profissões & Níveis"):
    """Módulo de registro de ofícios, níveis de maestria e fichas profissionais."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="minha_ficha",
        description="Exibe a sua ficha profissional completa com ofícios, maestrias e empregos."
    )
    @app_commands.describe(membro="Membro cuja ficha deseja consultar (padrão: você mesmo)")
    async def minha_ficha(self, interaction: discord.Interaction, membro: Optional[discord.Member] = None):
        await interaction.response.defer(ephemeral=True)
        target = membro or interaction.user
        embed = await build_character_sheet_embed(interaction.guild, target)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="definir_nivel_profissao",
        description="[Admin/Mestre] Define o nível de maestria profissional de um cidadão diretamente no SQLite."
    )
    @app_commands.describe(
        membro="Cidadão a ter o nível alterado",
        nivel="Nível de maestria a ser definido",
        tipo="Tipo de profissão a atualizar (Coleta, Artesanato ou Ambos)"
    )
    @app_commands.choices(
        nivel=[
            app_commands.Choice(name="⚪ Novato (Nível 1)", value="Novato"),
            app_commands.Choice(name="🟢 Aprendiz (Nível 2)", value="Aprendiz"),
            app_commands.Choice(name="🔵 Adepto (Nível 3)", value="Adepto"),
            app_commands.Choice(name="🟣 Especialista (Nível 4)", value="Especialista"),
            app_commands.Choice(name="🟡 Mestre (Nível 5)", value="Mestre"),
        ],
        tipo=[
            app_commands.Choice(name="🌿 Profissão de Coleta", value="gathering"),
            app_commands.Choice(name="🔨 Profissão de Artesanato", value="crafting"),
            app_commands.Choice(name="⭐ Ambas as Profissões", value="both"),
        ]
    )
    @app_commands.checks.has_permissions(manage_roles=True)
    async def definir_nivel_profissao(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nivel: app_commands.Choice[str],
        tipo: app_commands.Choice[str] = None
    ):
        await interaction.response.defer()

        target_type = tipo.value if tipo else "both"
        if target_type == "both":
            await db.set_member_both_levels(membro.id, interaction.guild_id, nivel.value)
        else:
            await db.set_member_profession_level(membro.id, interaction.guild_id, target_type, nivel.value)

        await sync_member_level_roles(interaction.guild, membro, nivel.value)
        lvl_info = get_level_info(nivel.value)

        embed = success_embed(
            "Nível de Maestria Definido! ⭐",
            f"👤 **Cidadão:** {membro.mention}\n"
            f"🏆 **Nível Atribuído:** {lvl_info['emoji']} **{nivel.value}** `{lvl_info['bar']}`\n"
            f"🎯 **Aplicação:** `{target_type.upper()}`\n"
            f"👑 **Definido por:** {interaction.user.mention}\n\n"
            f"💾 *Salvo no banco SQLite e cargo atualizado no Discord.*"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="criar_cargos_profissoes",
        description="Cria automaticamente todos os cargos de Coleta, Artesanato e os 5 Níveis de Maestria."
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def criar_cargos_profissoes(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        created = []
        already_exists = []

        color_gathering = discord.Color.from_rgb(106, 176, 76)
        color_crafting = discord.Color.from_rgb(230, 126, 34)
        all_profs = [(p["name"], color_gathering) for p in GATHERING_PROFESSIONS] + [(p["name"], color_crafting) for p in CRAFTING_PROFESSIONS]
        all_levels = [(lvl["name"], lvl["color"]) for lvl in PROFESSION_LEVELS]
        total_to_create = all_levels + all_profs

        for name, color in total_to_create:
            existing = discord.utils.get(guild.roles, name=name)
            if existing:
                already_exists.append(name)
            else:
                try:
                    role = await guild.create_role(
                        name=name,
                        color=color,
                        reason="Criação automática de cargos de profissões e níveis de Riften"
                    )
                    created.append(role.name)
                except discord.Forbidden:
                    return await interaction.followup.send(
                        embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para criar cargos no servidor."),
                        ephemeral=True
                    )

        desc = []
        if created:
            desc.append(f"✅ **Cargos Criados ({len(created)}):**\n" + ", ".join(f"`{c}`" for c in created))
        if already_exists:
            desc.append(f"ℹ️ **Já Existiam ({len(already_exists)}):**\n" + ", ".join(f"`{c}`" for c in already_exists))

        desc.append(
            "\n⭐ **Hierarquia de Níveis:**\n"
            "⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`"
        )

        embed = success_embed("Cargos de Profissões e Níveis Configurados!", "\n\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="painel_profissoes",
        description="Envia o painel interativo com menus para membros escolherem suas profissões e verem os níveis."
    )
    @app_commands.describe(
        titulo="Título do painel de profissões",
        descricao="Texto de instruções sobre o mercado e ofícios"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_profissoes(
        self,
        interaction: discord.Interaction,
        titulo: str = "Registro de Habilidades & Ofícios",
        descricao: str = (
            "Declare suas habilidades profissionais e evolua sua maestria na cidade:\n\n"
            "🌿 **Profissões de Coleta:** Colete matérias-primas nobres na natureza.\n"
            "🔨 **Profissões de Artesanato:** Forje armaduras, crie poções e fabrique mercadorias.\n\n"
            "⭐ **Graus de Maestria:**\n"
            "⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`\n\n"
            "👇 *Selecione sua Profissão nos menus abaixo e use os botões para consultar sua ficha ou alterar seu nível:*"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"🛡️⚒️ {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1046/1046857.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Economia & Ofícios", icon_url=interaction.guild.icon.url)

        view = ProfessionsPanelView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(
            embed=success_embed("Painel Publicado!", f"O painel foi enviado no canal {interaction.channel.mention}."),
            ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ProfessionsCog(bot))
