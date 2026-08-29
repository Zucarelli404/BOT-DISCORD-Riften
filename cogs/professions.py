"""
Cog de Gestão de Profissões e Níveis de Maestria para o Bot Riften.
Regra Oficial:
- Cada jogador possui 1 ÚNICA PROFISSÃO ativa por vez (podendo trocar no futuro).
- O Nível de Maestria (Novato, Aprendiz, Adepto, Especialista, Mestre) é vinculado ao trabalho.
- A Ficha Profissional contém: Nome / Profissão / Maestria / Lore (Opcional).
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List, Dict
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_CLAN, COLOR_WARNING


# Lista Oficial de Profissões de Riften
GATHERING_PROFESSIONS = [
    {"name": "Minerador", "emoji": "⛏️", "desc": "Extração de minérios brutos e pedras preciosas", "cat": "Coleta"},
    {"name": "Pescador", "emoji": "🎣", "desc": "Pesca em lagos e rios para abastecer a cidade", "cat": "Coleta"},
    {"name": "Artesão", "emoji": "🎨", "desc": "Coleta e confecção de matérias-primas artísticas", "cat": "Coleta"},
    {"name": "Caçador", "emoji": "🏹", "desc": "Caça de animais selvagens, peles e carnes", "cat": "Coleta"},
    {"name": "Herbalista", "emoji": "🌿", "desc": "Colheita de ervas raras, raízes e plantas alquímicas", "cat": "Coleta"},
    {"name": "Lenhador", "emoji": "🪓", "desc": "Corte de madeira e troncos para construções", "cat": "Coleta"},
    {"name": "Fazendeiro", "emoji": "🌾", "desc": "Cultivo de grãos, colheita e produtos agrícolas", "cat": "Coleta"},
]

CRAFTING_PROFESSIONS = [
    {"name": "Ferreiro-Armeiro", "emoji": "🛡️", "desc": "Forja armaduras pesadas, escudos e proteções", "cat": "Artesanato"},
    {"name": "Ferreiro-Armamentista", "emoji": "⚔️", "desc": "Forja espadas, machados e armas letais", "cat": "Artesanato"},
    {"name": "Joalheiro", "emoji": "💍", "desc": "Lapidação de joias, amuletos e anéis mágicos", "cat": "Artesanato"},
    {"name": "Alfaiate-Curtidor", "emoji": "🧵", "desc": "Trabalho em couro, tecidos nobres e vestes", "cat": "Artesanato"},
    {"name": "Carpinteiro", "emoji": "🪵", "desc": "Móveis, fortificações de madeira e reparos", "cat": "Artesanato"},
    {"name": "Cervejeiro", "emoji": "🍺", "desc": "Produção de hidromel e bebidas de taverna", "cat": "Artesanato"},
    {"name": "Cozinheiro", "emoji": "🍲", "desc": "Preparo de refeições nutritivas e banquetes", "cat": "Artesanato"},
    {"name": "Alquimista", "emoji": "🧪", "desc": "Destilação de poções de cura, vigor e venenos", "cat": "Artesanato"},
]

MILITARY_PROFESSIONS = [
    {"name": "Guarda", "emoji": "🛡️", "desc": "Defesa das muralhas, patrulhas urbanas e segurança de Riften", "cat": "Segurança & Militar"},
    {"name": "Recruta", "emoji": "🗡️", "desc": "Soldado em treinamento e patrulha da caserna", "cat": "Segurança & Militar"},
    {"name": "Capitão", "emoji": "⚔️", "desc": "Oficial da guarnição e comando de tropas", "cat": "Segurança & Militar"},
    {"name": "Mestre de Armas", "emoji": "🪖", "desc": "Treinamento tático e disciplina militar", "cat": "Segurança & Militar"},
    {"name": "Alto-Capitão", "emoji": "⚜️", "desc": "Oficial superior da guarda de Riften", "cat": "Segurança & Militar"},
    {"name": "Lorde Comandante", "emoji": "👑", "desc": "Autoridade suprema das forças armadas", "cat": "Segurança & Militar"},
]

ALL_PROFESSIONS = GATHERING_PROFESSIONS + CRAFTING_PROFESSIONS + MILITARY_PROFESSIONS
ALL_PROF_NAMES = [p["name"] for p in ALL_PROFESSIONS]

# Níveis de Maestria Profissional (1 a 5)
PROFESSION_LEVELS = [
    {"name": "Novato", "emoji": "⚪", "rank": 1, "bar": "▰▱▱▱▱", "color": discord.Color.from_rgb(189, 195, 199), "desc": "Iniciante na profissão"},
    {"name": "Aprendiz", "emoji": "🟢", "rank": 2, "bar": "▰▰▱▱▱", "color": discord.Color.from_rgb(46, 204, 113), "desc": "Domina as técnicas básicas"},
    {"name": "Adepto", "emoji": "🔵", "rank": 3, "bar": "▰▰▰▱▱", "color": discord.Color.from_rgb(52, 152, 219), "desc": "Profissional competente e regular"},
    {"name": "Especialista", "emoji": "🟣", "rank": 4, "bar": "▰▰▰▰▱", "color": discord.Color.from_rgb(155, 89, 182), "desc": "Alta habilidade e peças refinadas"},
    {"name": "Mestre", "emoji": "🟡", "rank": 5, "bar": "▰▰▰▰▰", "color": discord.Color.from_rgb(241, 196, 15), "desc": "Autoridade máxima no ofício"},
]

LEVEL_NAMES = [lvl["name"] for lvl in PROFESSION_LEVELS]


def get_level_info(level_name: str) -> Dict:
    """Retorna os dados visuais do nível de maestria."""
    for lvl in PROFESSION_LEVELS:
        if lvl["name"].lower() == (level_name or "").lower():
            return lvl
    return PROFESSION_LEVELS[0]


def get_profession_info(prof_name: str) -> Dict:
    """Retorna metadados da profissão."""
    for p in ALL_PROFESSIONS:
        if p["name"].lower() == (prof_name or "").lower():
            return p
    for p in ALL_PROFESSIONS:
        if p["name"].lower() in (prof_name or "").lower() or (prof_name or "").lower() in p["name"].lower():
            return p
    return {"name": prof_name or "Nenhuma", "emoji": "⚒️", "desc": "Ofício de Riften", "cat": "Geral"}


async def detect_player_profession_from_discord(guild: discord.Guild, member: discord.Member) -> Dict[str, str]:
    """Detecta automaticamente se o membro possui tags/cargos de Profissão ou Nível no Discord."""
    member_role_names_lower = [r.name.lower() for r in member.roles]

    detected_prof = None
    detected_cat = None
    detected_level = None

    # 1. Procura nas profissões de Coleta e Artesanato
    for p in GATHERING_PROFESSIONS + CRAFTING_PROFESSIONS:
        if p["name"].lower() in member_role_names_lower:
            detected_prof = p["name"]
            detected_cat = p["cat"]
            break

    # 2. Procura em cargos militares/Guarda
    if not detected_prof:
        for p in MILITARY_PROFESSIONS:
            if p["name"].lower() in member_role_names_lower or (p["name"].lower() == "guarda" and any("guarda" in r for r in member_role_names_lower)):
                detected_prof = p["name"]
                detected_cat = p["cat"]
                break

    # 3. Procura por cargo de nível (Novato, Aprendiz, Adepto, Especialista, Mestre)
    for lvl in reversed(PROFESSION_LEVELS):
        if lvl["name"].lower() in member_role_names_lower:
            detected_level = lvl["name"]
            break

    return {
        "profession": detected_prof,
        "category": detected_cat,
        "level": detected_level
    }


async def sync_profession_and_level_roles(guild: discord.Guild, member: discord.Member, new_prof: str, level_name: str):
    """Sincroniza os cargos da profissão única e do nível de maestria no Discord."""
    # 1. Remove qualquer outro cargo de profissão antigo
    to_remove_profs = [r for r in member.roles if r.name in ALL_PROF_NAMES and r.name != new_prof]
    if to_remove_profs:
        try:
            await member.remove_roles(*to_remove_profs, reason="Troca de profissão ativa")
        except discord.Forbidden:
            pass

    # 2. Adiciona o cargo da nova profissão
    target_prof_role = discord.utils.get(guild.roles, name=new_prof)
    if target_prof_role and target_prof_role not in member.roles:
        try:
            await member.add_roles(target_prof_role, reason="Atribuição de profissão ativa")
        except discord.Forbidden:
            pass

    # 3. Remove outros cargos de nível e adiciona o atual
    to_remove_levels = [r for r in member.roles if r.name in set(LEVEL_NAMES) and r.name != level_name]
    if to_remove_levels:
        try:
            await member.remove_roles(*to_remove_levels, reason="Atualização de nível de maestria")
        except discord.Forbidden:
            pass

    target_lvl_role = discord.utils.get(guild.roles, name=level_name)
    if target_lvl_role and target_lvl_role not in member.roles:
        try:
            await member.add_roles(target_lvl_role, reason="Atribuição de nível de maestria")
        except discord.Forbidden:
            pass


async def build_character_sheet_embed(guild: discord.Guild, member: discord.Member) -> discord.Embed:
    """Gera o Embed rico da Ficha Oficial do Cidadão: Nome / Profissão / Maestria / Lore."""
    prof_data = await db.get_player_profession(member.id, guild.id) or {}
    discord_detected = await detect_player_profession_from_discord(guild, member)
    
    char_name = prof_data.get("char_name") or member.display_name
    profession = prof_data.get("profession") or discord_detected.get("profession") or "Nenhuma declarada"
    category = prof_data.get("category") or discord_detected.get("category") or ("Coleta" if any(p["name"] == profession for p in GATHERING_PROFESSIONS) else "Artesanato")
    level = prof_data.get("level") or discord_detected.get("level") or "Novato"
    lore = prof_data.get("lore") or ""

    # Se a profissão ou nível foi detectada pelos cargos do Discord mas não estava no SQLite, auto-sincroniza
    if discord_detected.get("profession") or discord_detected.get("level"):
        try:
            if discord_detected.get("profession"):
                await db.set_player_profession(
                    user_id=member.id,
                    guild_id=guild.id,
                    profession=profession,
                    category=category,
                    char_name=member.display_name
                )
            if discord_detected.get("level"):
                await db.set_player_level(member.id, guild.id, level)
        except Exception:
            pass

    p_info = get_profession_info(profession)
    l_info = get_level_info(level)

    clan_data = await db.get_user_clan(member.id, guild.id)
    clan_name = clan_data["name"] if clan_data else None

    embed = clan_embed(
        f"📜 Ficha de Personagem — {char_name}",
        f"Registro oficial de cidadania e maestria profissional em Riften:\n───────────────────────────"
    )

    # 1. Nome
    embed.add_field(
        name="👤 Nome do Cidadão",
        value=f"{member.mention} (`{char_name}`)" + (f"\n👑 **Casa:** `{clan_name}`" if clan_name else ""),
        inline=False
    )

    # 2. Profissão
    if profession and profession != "Nenhuma declarada":
        prof_display = f"{p_info['emoji']} **{profession}** `[{category}]`\n📝 *{p_info['desc']}*"
    else:
        prof_display = "❌ *Nenhuma profissão selecionada ainda.*\n👉 *Escolha uma profissão nos menus do painel!*"
    
    embed.add_field(name="⚒️ Profissão Única", value=prof_display, inline=False)

    # 3. Maestria
    embed.add_field(
        name="⭐ Nível de Maestria",
        value=(
            f"{l_info['emoji']} **{l_info['name']}** (Grau {l_info['rank']}/5)\n"
            f"📊 Progresso: `{l_info['bar']}`\n"
            f"📖 *{l_info['desc']}*"
        ),
        inline=False
    )

    # 4. Lore (Opcional)
    if lore.strip():
        embed.add_field(name="📜 História & Lore do Personagem", value=f"*{lore}*", inline=False)
    else:
        embed.add_field(
            name="📜 História & Lore (Opcional)",
            value="*Nenhuma história registrada ainda.*\n*Clique no botão **✍️ Editar Lore** abaixo para registrar o passado do seu personagem!*",
            inline=False
        )

    if member.display_avatar:
        embed.set_thumbnail(url=member.display_avatar.url)

    embed.set_footer(text="Riften • Livro Oficial de Cidadãos & Mestres")
    return embed


# ==============================================================================
# MODAL PARA EDITAR A LORE DO PERSONAGEM
# ==============================================================================
class LoreEditModal(discord.ui.Modal, title="História & Lore do Personagem"):
    lore_input = discord.ui.TextInput(
        label="História / Passado do Personagem",
        style=discord.TextStyle.paragraph,
        placeholder="Escreva aqui a origem, motivações ou biografia do seu personagem em Riften...",
        required=True,
        max_length=1500
    )

    def __init__(self, current_lore: str = ""):
        super().__init__()
        if current_lore:
            self.lore_input.default = current_lore

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        new_lore = self.lore_input.value.strip()
        await db.set_player_lore(interaction.user.id, interaction.guild_id, new_lore)

        embed = await build_character_sheet_embed(interaction.guild, interaction.user)
        view = CharacterSheetView(interaction.user.id)
        await interaction.followup.send(
            content="✅ **Sua história/lore foi registrada com sucesso!**",
            embed=embed,
            view=view,
            ephemeral=True
        )


# ==============================================================================
# VIEWS INTERATIVAS
# ==============================================================================
class CharacterSheetView(discord.ui.View):
    """View anexada à Ficha do Personagem."""
    def __init__(self, user_id: int):
        super().__init__(timeout=120)
        self.user_id = user_id

    @discord.ui.button(label="Editar Lore", style=discord.ButtonStyle.secondary, emoji="✍️")
    async def edit_lore_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ Apenas o dono da ficha pode editar sua história.", ephemeral=True)
        
        prof_data = await db.get_player_profession(interaction.user.id, interaction.guild_id) or {}
        current_lore = prof_data.get("lore", "")
        await interaction.response.send_modal(LoreEditModal(current_lore))

    @discord.ui.button(label="Definir Nível", style=discord.ButtonStyle.primary, emoji="⭐")
    async def change_level_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.user_id:
            return await interaction.response.send_message("❌ Apenas o dono da ficha pode definir seu nível.", ephemeral=True)
        
        view = LevelSelectionView(user_id=interaction.user.id)
        embed = clan_embed(
            "⭐ Definir Grau de Maestria Profissional",
            "Selecione o grau de maestria correspondente ao seu trabalho atual:\n\n"
            "⚪ **Novato:** Iniciante na profissão (Nível 1)\n"
            "🟢 **Aprendiz:** Já domina o básico do ofício (Nível 2)\n"
            "🔵 **Adepto:** Profissional habilitado e constante (Nível 3)\n"
            "🟣 **Especialista:** Alta habilidade e peças refinadas (Nível 4)\n"
            "🟡 **Mestre:** Autoridade máxima na arte e manufatura (Nível 5)"
        )
        await interaction.response.send_message(embed=embed, view=view, ephemeral=True)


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
            placeholder="🌿 Escolha sua Profissão (Coleta)...",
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

        # 1. Salva a nova profissão única no SQLite
        await db.set_player_profession(
            user_id=member.id,
            guild_id=guild.id,
            profession=selected_prof,
            category="Coleta",
            char_name=member.display_name
        )

        prof_data = await db.get_player_profession(member.id, guild.id) or {}
        level = prof_data.get("level", "Novato")

        # 2. Sincroniza cargos no Discord
        await sync_profession_and_level_roles(guild, member, selected_prof, level)
        lvl_info = get_level_info(level)
        p_info = get_profession_info(selected_prof)

        embed = success_embed(
            "Profissão Ativa Definida!",
            f"👤 **Cidadão:** {member.mention}\n"
            f"🌿 **Profissão Escolhida:** {p_info['emoji']} **{selected_prof}** `[Coleta]`\n"
            f"⭐ **Nível de Maestria:** {lvl_info['emoji']} **{lvl_info['name']}** `{lvl_info['bar']}`\n\n"
            f"ℹ️ *Esta é a sua profissão única ativa. Você pode trocá-la a qualquer momento!*"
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
            placeholder="🔨 Escolha sua Profissão (Artesanato / Comércio)...",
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

        # 1. Salva a nova profissão única no SQLite
        await db.set_player_profession(
            user_id=member.id,
            guild_id=guild.id,
            profession=selected_prof,
            category="Artesanato",
            char_name=member.display_name
        )

        prof_data = await db.get_player_profession(member.id, guild.id) or {}
        level = prof_data.get("level", "Novato")

        # 2. Sincroniza cargos no Discord
        await sync_profession_and_level_roles(guild, member, selected_prof, level)
        lvl_info = get_level_info(level)
        p_info = get_profession_info(selected_prof)

        embed = success_embed(
            "Profissão Ativa Definida!",
            f"👤 **Cidadão / Comerciante:** {member.mention}\n"
            f"🔨 **Profissão Escolhida:** {p_info['emoji']} **{selected_prof}** `[Artesanato]`\n"
            f"⭐ **Nível de Maestria:** {lvl_info['emoji']} **{lvl_info['name']}** `{lvl_info['bar']}`\n\n"
            f"ℹ️ *Esta é a sua profissão única ativa. Você pode trocá-la a qualquer momento!*"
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
                description=f"Grau {lvl['rank']}/5 • {lvl['desc']}"
            )
            for lvl in PROFESSION_LEVELS
        ]

        select = discord.ui.Select(
            placeholder="⭐ Escolha seu Grau de Maestria...",
            min_values=1,
            max_values=1,
            options=options,
            custom_id="prof_level_select"
        )
        select.callback = self.level_selected
        self.add_item(select)

    async def level_selected(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        selected_level = interaction.data["values"][0]
        guild = interaction.guild
        member = interaction.user

        await db.set_player_level(member.id, guild.id, selected_level)

        prof_data = await db.get_player_profession(member.id, guild.id) or {}
        prof_name = prof_data.get("profession", "")
        await sync_profession_and_level_roles(guild, member, prof_name, selected_level)

        lvl_info = get_level_info(selected_level)

        embed = success_embed(
            "Nível de Maestria Atualizado! ⭐",
            f"👤 **Cidadão:** {member.mention}\n"
            f"🏆 **Novo Grau:** {lvl_info['emoji']} **{selected_level}** (Grau {lvl_info['rank']}/5)\n"
            f"📊 **Progresso:** `{lvl_info['bar']}`\n"
            f"🎖️ **Cargo Discord:** O cargo `{selected_level}` foi atribuído ao seu perfil!\n\n"
            f"✨ *Sua maestria no ofício de **{prof_name or 'Trabalhador'}** agora é reconhecida em Riften.*"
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
        view = CharacterSheetView(interaction.user.id)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(
        label="Definir Nível",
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
            "Selecione no menu abaixo o seu grau de especialização técnica no ofício:\n\n"
            "⚪ **Novato:** Iniciante na profissão (Nível 1)\n"
            "🟢 **Aprendiz:** Já domina o básico do ofício (Nível 2)\n"
            "🔵 **Adepto:** Profissional habilitado e constante (Nível 3)\n"
            "🟣 **Especialista:** Alta habilidade e peças refinadas (Nível 4)\n"
            "🟡 **Mestre:** Autoridade máxima na arte e manufatura (Nível 5)"
        )
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(
        label="Editar Lore",
        style=discord.ButtonStyle.secondary,
        emoji="✍️",
        custom_id="prof_panel:edit_lore",
        row=2
    )
    async def edit_lore_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        prof_data = await db.get_player_profession(interaction.user.id, interaction.guild_id) or {}
        current_lore = prof_data.get("lore", "")
        await interaction.response.send_modal(LoreEditModal(current_lore))


class ProfessionsCog(commands.Cog, name="Profissões & Níveis"):
    """Módulo de registro de ofícios, níveis de maestria e fichas profissionais."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="minha_ficha",
        description="Exibe a sua ficha oficial: Nome, Profissão, Maestria e Lore."
    )
    @app_commands.describe(membro="Membro cuja ficha deseja consultar (padrão: você mesmo)")
    async def minha_ficha(self, interaction: discord.Interaction, membro: Optional[discord.Member] = None):
        await interaction.response.defer(ephemeral=True)
        target = membro or interaction.user
        embed = await build_character_sheet_embed(interaction.guild, target)
        view = CharacterSheetView(target.id) if target.id == interaction.user.id else None
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @app_commands.command(
        name="definir_nivel_profissao",
        description="[Admin/Mestre] Define o nível de maestria profissional de um cidadão diretamente no SQLite."
    )
    @app_commands.describe(
        membro="Cidadão a ter o nível alterado",
        nivel="Nível de maestria a ser definido"
    )
    @app_commands.choices(
        nivel=[
            app_commands.Choice(name="⚪ Novato (Nível 1)", value="Novato"),
            app_commands.Choice(name="🟢 Aprendiz (Nível 2)", value="Aprendiz"),
            app_commands.Choice(name="🔵 Adepto (Nível 3)", value="Adepto"),
            app_commands.Choice(name="🟣 Especialista (Nível 4)", value="Especialista"),
            app_commands.Choice(name="🟡 Mestre (Nível 5)", value="Mestre"),
        ]
    )
    @app_commands.checks.has_permissions(manage_roles=True)
    async def definir_nivel_profissao(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nivel: app_commands.Choice[str]
    ):
        await interaction.response.defer()

        await db.set_player_level(membro.id, interaction.guild_id, nivel.value)
        prof_data = await db.get_player_profession(membro.id, interaction.guild_id) or {}
        prof_name = prof_data.get("profession", "")
        await sync_profession_and_level_roles(interaction.guild, membro, prof_name, nivel.value)

        lvl_info = get_level_info(nivel.value)

        embed = success_embed(
            "Nível de Maestria Definido! ⭐",
            f"👤 **Cidadão:** {membro.mention}\n"
            f"🏆 **Nível Atribuído:** {lvl_info['emoji']} **{nivel.value}** `{lvl_info['bar']}`\n"
            f"⚒️ **Ofício Ativo:** `{prof_name or 'Não declarado'}`\n"
            f"👑 **Definido por:** {interaction.user.mention}\n\n"
            f"💾 *Salvo diretamente no banco SQLite e sincronizado no Discord.*"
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
        description="Publica o painel de Profissões, Níveis de Maestria e Fichas de Personagem."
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
            "Declare sua profissão única na cidade e evolua sua maestria profissional:\n\n"
            "🌿 **Profissões de Coleta:** Colete matérias-primas nobres na natureza.\n"
            "🔨 **Profissões de Artesanato:** Forje armaduras, crie poções e fabrique mercadorias.\n\n"
            "⭐ **Graus de Maestria:**\n"
            "⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`\n\n"
            "📌 *Regra:* Cada cidadão possui **1 profissão ativa** por vez (com possibilidade de troca).\n"
            "👇 *Selecione sua Profissão abaixo ou use os botões para consultar sua ficha, definir seu nível ou editar sua lore:*"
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
