"""
Cog de Registro de Identidade e Profissões para o Bot Riften.
- Registro de Identidade do Cidadão (Nome do Personagem, Cidadania).
- Escolha de Profissão Única (Coleta, Artesanato/Comércio ou Guarda).
- Alistamento Militar na Guarda perante os Capitães.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List, Dict
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_CLAN, COLOR_WARNING, COLOR_ERROR


# ==============================================================================
# DEFINIÇÕES OFICIAIS DE PROFISSÕES & CARREIRAS DE RIFTEN
# ==============================================================================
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
    """Detecta automaticamente se o membro possui cargos de Profissão no Discord."""
    member_role_names_lower = [r.name.lower() for r in member.roles]

    detected_prof = None
    detected_cat = None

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

    return {
        "profession": detected_prof,
        "category": detected_cat
    }


async def sync_profession_roles(guild: discord.Guild, member: discord.Member, new_prof: str):
    """Sincroniza os cargos da profissão única no Discord."""
    to_remove_profs = [r for r in member.roles if r.name in ALL_PROF_NAMES and r.name != new_prof]
    if to_remove_profs:
        try:
            await member.remove_roles(*to_remove_profs, reason="Troca de profissão ativa")
        except discord.Forbidden:
            pass

    target_prof_role = discord.utils.get(guild.roles, name=new_prof)
    if target_prof_role and target_prof_role not in member.roles:
        try:
            await member.add_roles(target_prof_role, reason="Atribuição de profissão ativa")
        except discord.Forbidden:
            pass


# ==============================================================================
# MODALS: REGISTRO DE IDENTIDADE & ALISTAMENTO NA GUARDA
# ==============================================================================
class IdentityRegistrationModal(discord.ui.Modal, title="Registro de Identidade de Riften"):
    char_name = discord.ui.TextInput(
        label="Nome do Personagem no RPG",
        placeholder="Digite como deseja ser chamado nas crônicas de Riften...",
        min_length=2,
        max_length=25,
        required=True
    )
    lore_input = discord.ui.TextInput(
        label="História / Lore de Origem (Opcional)",
        style=discord.TextStyle.paragraph,
        placeholder="Conte brevemente suas origens, motivações ou biografia...",
        required=False,
        max_length=1500
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        guild = interaction.guild
        member = interaction.user
        name_val = self.char_name.value.strip()
        lore_val = self.lore_input.value.strip()

        # 1. Salva no SQLite
        prof_data = await db.get_player_profession(member.id, guild.id) or {}
        cur_prof = prof_data.get("profession", "")
        cur_cat = prof_data.get("category", "")
        
        await db.set_player_profession(member.id, guild.id, cur_prof, cur_cat, name_val)
        if lore_val:
            await db.set_player_lore(member.id, guild.id, lore_val)

        await db.register_or_update_clan_member(
            user_id=member.id,
            guild_id=guild.id,
            char_name=name_val,
            notes=lore_val
        )

        # 2. Atualiza Nickname no Discord
        try:
            new_nick = f"[{cur_prof or 'Cidadão'}] {name_val}" if cur_prof else name_val
            await member.edit(nick=new_nick[:32], reason="Registro de Identidade")
        except discord.Forbidden:
            pass

        # 3. Atribui Cargo de Cidadão se configurado
        settings = await db.get_guild_settings(guild.id) or {}
        role_cid_id = settings.get("role_cidadao_id")
        if role_cid_id:
            role_cid = guild.get_role(role_cid_id)
            if role_cid and role_cid not in member.roles:
                try:
                    await member.add_roles(role_cid, reason="Registro de Identidade")
                except discord.Forbidden:
                    pass

        embed = success_embed(
            "Identidade Registrada com Sucesso! 🪪",
            f"👤 **Cidadão:** {member.mention}\n"
            f"🗡️ **Nome de Personagem:** `{name_val}`\n"
            f"🏛️ **Cidadania:** Cidadão Oficial de Riften\n"
            + (f"\n📜 **História / Lore:**\n*{lore_val}*" if lore_val else "")
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class GuardEnlistmentModal(discord.ui.Modal, title="Alistamento na Guarda de Riften"):
    char_name = discord.ui.TextInput(
        label="Nome do Personagem",
        placeholder="Digite seu nome para o livro da caserna...",
        min_length=2,
        max_length=25,
        required=True
    )
    motivation = discord.ui.TextInput(
        label="Motivação & Experiência em Combate",
        style=discord.TextStyle.paragraph,
        placeholder="Por que deseja empunhar a espada e proteger as muralhas de Riften?",
        required=True,
        max_length=500
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        guild = interaction.guild
        member = interaction.user
        settings = await db.get_guild_settings(guild.id) or {}

        # 1. Verifica se já possui pedido pendente
        pending = await db.get_pending_guard_application(guild.id, member.id)
        if pending:
            return await interaction.followup.send(
                embed=warning_embed("Alistamento Já Enviado", "Você já possui um pedido de alistamento aguardando decisão dos Capitães!"),
                ephemeral=True
            )

        guard_chan_id = settings.get("guard_requests_channel_id") or settings.get("log_channel_id")
        guard_chan = guild.get_channel(guard_chan_id) if guard_chan_id else interaction.channel

        role_cap_id = settings.get("role_capitao_id")
        role_cap = guild.get_role(role_cap_id) if role_cap_id else None

        app_embed = clan_embed(
            "🛡️ Novo Pedido de Alistamento Militar",
            f"Um novo voluntário apresentou-se aos portões da **Guarda de Riften**!"
        )
        app_embed.add_field(name="👤 Voluntário", value=member.mention, inline=True)
        app_embed.add_field(name="🗡️ Nome de Personagem", value=f"`{self.char_name.value}`", inline=True)
        app_embed.add_field(name="📜 Motivação Militar", value=self.motivation.value, inline=False)
        app_embed.add_field(name="⏳ Status", value="*Aguardando avaliação dos Capitães da Guarda*", inline=False)

        if member.display_avatar:
            app_embed.set_thumbnail(url=member.display_avatar.url)

        from cogs.welcome import GuardApprovalView
        view = GuardApprovalView()
        mention_str = role_cap.mention if role_cap else "⚔️ **Aos Capitães da Guarda:**"

        try:
            msg = await guard_chan.send(content=mention_str, embed=app_embed, view=view)
            await db.create_guard_application(
                guild_id=guild.id,
                user_id=member.id,
                char_name=self.char_name.value,
                bio=self.motivation.value,
                message_id=msg.id,
                channel_id=guard_chan.id
            )
        except Exception:
            return await interaction.followup.send(
                embed=error_embed("Erro de Envio", "Não foi possível enviar a requisição ao canal da caserna."),
                ephemeral=True
            )

        resp_embed = success_embed(
            "Alistamento Encaminhado com Sucesso! ⚔️",
            f"Saudações, `{self.char_name.value}`!\n\n"
            f"Seu pedido de alistamento foi entregue aos **Capitães da Guarda**.\n"
            f"Assim que for avaliado, você receberá a confirmação e sua patente de **Recruta**.\n\n"
            f"⏳ *\"Muralhas não recuam. Aguarde o chamado!\"*"
        )
        await interaction.followup.send(embed=resp_embed, ephemeral=True)


# ==============================================================================
# VIEWS INTERATIVAS DO PAINEL CENTRAL DE OFÍCIOS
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
            placeholder="🌿 Escolha seu Ofício de Coleta...",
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

        await db.set_player_profession(
            user_id=member.id,
            guild_id=guild.id,
            profession=selected_prof,
            category="Coleta",
            char_name=member.display_name
        )

        await sync_profession_roles(guild, member, selected_prof)
        p_info = get_profession_info(selected_prof)

        embed = success_embed(
            "Ofício de Coleta Definido!",
            f"👤 **Cidadão:** {member.mention}\n"
            f"🌿 **Profissão Ativa:** {p_info['emoji']} **{selected_prof}** `[Coleta]`\n"
            f"📝 *{p_info['desc']}*\n\n"
            f"📦 *O cargo **{selected_prof}** foi atribuído ao seu perfil no Discord!*"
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
            placeholder="🔨 Escolha seu Ofício de Artesanato / Comércio...",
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

        await db.set_player_profession(
            user_id=member.id,
            guild_id=guild.id,
            profession=selected_prof,
            category="Artesanato",
            char_name=member.display_name
        )

        await sync_profession_roles(guild, member, selected_prof)
        p_info = get_profession_info(selected_prof)

        embed = success_embed(
            "Ofício de Artesanato Definido!",
            f"👤 **Comerciante / Artesão:** {member.mention}\n"
            f"🔨 **Profissão Ativa:** {p_info['emoji']} **{selected_prof}** `[Artesanato]`\n"
            f"📝 *{p_info['desc']}*\n\n"
            f"💰 *O cargo **{selected_prof}** foi atribuído ao seu perfil no Discord!*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class ProfessionsPanelView(discord.ui.View):
    """View persistente unificada do Centro de Identidade & Ofícios de Riften."""
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(GatheringSelect())
        self.add_item(CraftingSelect())

    @discord.ui.button(
        label="Registrar Identidade",
        style=discord.ButtonStyle.secondary,
        emoji="🪪",
        custom_id="prof_panel:identity",
        row=2
    )
    async def identity_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(IdentityRegistrationModal())
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label="Alistar na Guarda",
        style=discord.ButtonStyle.danger,
        emoji="⚔️",
        custom_id="prof_panel:enlist",
        row=2
    )
    async def enlist_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(GuardEnlistmentModal())
            except discord.HTTPException:
                pass


class ProfessionsCog(commands.Cog, name="Identidade & Ofícios"):
    """Módulo central unificado de Identidade e Profissões."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(
        name="criar_cargos_profissoes",
        description="Cria automaticamente todos os cargos de Coleta e Artesanato de Riften no servidor."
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

        for name, color in all_profs:
            existing = discord.utils.get(guild.roles, name=name)
            if existing:
                already_exists.append(f"`{name}`")
            else:
                try:
                    role = await guild.create_role(
                        name=name,
                        color=color,
                        reason="Criação automática de cargos de profissões de Riften"
                    )
                    created.append(f"`{role.name}`")
                except discord.Forbidden:
                    return await interaction.followup.send(
                        embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para criar cargos no servidor."),
                        ephemeral=True
                    )

        desc = []
        if created:
            desc.append(f"✅ **Cargos Criados ({len(created)}):**\n" + ", ".join(created))
        if already_exists:
            desc.append(f"ℹ️ **Já Existiam ({len(already_exists)}):**\n" + ", ".join(already_exists))

        embed = success_embed("Cargos de Profissões Configurados!", "\n\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="painel_registro",
        description="Publica o Painel Unificado de Registro de Identidade e Ofícios de Riften."
    )
    @app_commands.describe(
        titulo="Título do painel central",
        descricao="Instruções de registro e cidadania"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_registro(
        self,
        interaction: discord.Interaction,
        titulo: str = "Registro Oficial de Riften — Identidade & Ofícios",
        descricao: str = (
            "Seja bem-vindo(a) aos livros oficiais de **Riften**!\n\n"
            "🪪 **1. Identidade & Cidadania:** Registre seu Nome e Cidadania de RPG.\n"
            "🌿 **2. Profissões de Coleta:** Colete matérias-primas nobres na natureza.\n"
            "🔨 **3. Artesanato & Comércio:** Forje armaduras, crie poções e negocie.\n"
            "⚔️ **4. Carreira Militar:** Aliste-se na Guarda perante os Capitães.\n\n"
            "📌 *Regra:* Cada cidadão possui **1 profissão ativa** por vez (com possibilidade de troca).\n"
            "👇 *Selecione sua Profissão nos menus abaixo ou utilize os botões para registrar sua identidade e alistar-se:*"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"🏰 {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/2592/2592317.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Registro & Ofícios", icon_url=interaction.guild.icon.url)

        view = ProfessionsPanelView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(
            embed=success_embed("Painel Publicado!", f"O painel foi enviado com sucesso em {interaction.channel.mention}."),
            ephemeral=True
        )

    @app_commands.command(
        name="painel_profissoes",
        description="Publica o painel de Identidade e Profissões."
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_profissoes(self, interaction: discord.Interaction):
        await self.painel_registro(interaction=interaction)


async def setup(bot: commands.Bot):
    await bot.add_cog(ProfessionsCog(bot))
