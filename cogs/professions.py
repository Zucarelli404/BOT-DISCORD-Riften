"""
Cog de Gestão de Profissões (Coleta & Artesanato) e Níveis de Maestria para o Bot Riften.
Níveis: Novato, Aprendiz, Adepto, Especialista, Mestre.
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
            custom_id="prof_select:gathering"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        selected_prof = self.values[0]
        guild = interaction.guild
        member = interaction.user

        # 1. Atualiza no Banco de Dados
        await db.set_member_profession(member.id, guild.id, "gathering", selected_prof)
        prof_data = await db.get_member_professions(member.id, guild.id) or {}
        g_level = prof_data.get("gathering_level", "Novato")

        # 2. Sincroniza Cargos da Profissão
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

        # 3. Sincroniza Cargo de Nível (Novato, Aprendiz, etc.)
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
            custom_id="prof_select:crafting"
        )

    async def callback(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        selected_prof = self.values[0]
        guild = interaction.guild
        member = interaction.user

        # 1. Atualiza no Banco de Dados
        await db.set_member_profession(member.id, guild.id, "crafting", selected_prof)
        prof_data = await db.get_member_professions(member.id, guild.id) or {}
        c_level = prof_data.get("crafting_level", "Novato")

        # 2. Sincroniza Cargos no Discord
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

        # 3. Sincroniza Cargo de Nível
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


class ProfessionsPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(GatheringSelect())
        self.add_item(CraftingSelect())


class ProfessionsCog(commands.Cog, name="Profissões & Níveis"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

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

        # 1. Cargos de Coleta e Artesanato
        color_gathering = discord.Color.from_rgb(106, 176, 76)
        color_crafting = discord.Color.from_rgb(230, 126, 34)
        all_profs = [(p["name"], color_gathering) for p in GATHERING_PROFESSIONS] + [(p["name"], color_crafting) for p in CRAFTING_PROFESSIONS]

        # 2. Cargos de Nível (Novato, Aprendiz, Adepto, Especialista, Mestre)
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
        titulo: str = "Centro de Ofícios & Mercado de Riften",
        descricao: str = (
            "Declare suas habilidades profissionais e evolua sua maestria na cidade:\n\n"
            "🌿 **Profissões de Coleta:** Colete matérias-primas nobres na natureza.\n"
            "🔨 **Profissões de Artesanato:** Forje armaduras, crie poções e fabrique mercadorias.\n\n"
            "⭐ **Graus de Maestria:**\n"
            "⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`\n\n"
            "👇 *Selecione sua Profissão nos menus abaixo para receber seu cargo e começar como Novato:*"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"⚒️ {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1046/1046857.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Economia & Ofícios", icon_url=interaction.guild.icon.url)

        view = ProfessionsPanelView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(
            embed=success_embed("Painel Enviado!", "O painel de profissões foi publicado com sucesso no canal."),
            ephemeral=True
        )

    @app_commands.command(
        name="profissao_definir_nivel",
        description="[Admin/Mestre] Define manualmente o nível de maestria da profissão de um membro."
    )
    @app_commands.describe(
        membro="Membro que terá o nível atualizado",
        tipo="Escolha se deseja alterar o nível de Coleta ou de Artesanato",
        nivel="Novo nível de maestria"
    )
    @app_commands.choices(
        tipo=[
            app_commands.Choice(name="🌿 Coleta", value="gathering"),
            app_commands.Choice(name="🔨 Artesanato", value="crafting")
        ],
        nivel=[
            app_commands.Choice(name="⚪ Novato", value="Novato"),
            app_commands.Choice(name="🟢 Aprendiz", value="Aprendiz"),
            app_commands.Choice(name="🔵 Adepto", value="Adepto"),
            app_commands.Choice(name="🟣 Especialista", value="Especialista"),
            app_commands.Choice(name="🟡 Mestre", value="Mestre"),
        ]
    )
    async def profissao_definir_nivel(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        tipo: app_commands.Choice[str],
        nivel: app_commands.Choice[str]
    ):
        if not interaction.user.guild_permissions.manage_roles and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Permissão Negada", "Você não tem permissão para gerenciar níveis de profissão."),
                ephemeral=True
            )
            return

        prof_data = await db.get_member_professions(membro.id, interaction.guild_id)
        if not prof_data:
            await interaction.response.send_message(
                embed=warning_embed("Sem Profissão", f"{membro.mention} ainda não escolheu nenhuma profissão."),
                ephemeral=True
            )
            return

        tipo_val = tipo.value
        prof_nome = prof_data.get("gathering_prof") if tipo_val == "gathering" else prof_data.get("crafting_prof")

        if not prof_nome:
            await interaction.response.send_message(
                embed=warning_embed("Profissão Inexistente", f"{membro.mention} não possui uma profissão de {tipo.name} cadastrada."),
                ephemeral=True
            )
            return

        # Atualiza no banco
        await db.set_member_profession_level(membro.id, interaction.guild_id, tipo_val, nivel.value)

        # Sincroniza cargo de nível no Discord
        lvl_info = get_level_info(nivel.value)
        await sync_member_level_roles(interaction.guild, membro, lvl_info["name"])

        embed = success_embed(
            "Nível de Maestria Atualizado!",
            f"👤 **Membro:** {membro.mention}\n"
            f"⚒️ **Profissão:** `{prof_nome}` ({tipo.name})\n"
            f"⭐ **Novo Grau de Maestria:** {lvl_info['emoji']} **{lvl_info['name']}**\n"
            f"📊 **Barra de Habilidade:** `{lvl_info['bar']}`\n"
            f"🎖️ **Cargo Atualizado:** `{lvl_info['name']}`"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="profissao_promover",
        description="[Admin/Mestre] Promove o membro para o próximo nível de maestria (ex: Novato -> Aprendiz)."
    )
    @app_commands.describe(
        membro="Membro a ser promovido",
        tipo="Promover na profissão de Coleta ou Artesanato"
    )
    @app_commands.choices(
        tipo=[
            app_commands.Choice(name="🌿 Coleta", value="gathering"),
            app_commands.Choice(name="🔨 Artesanato", value="crafting")
        ]
    )
    async def profissao_promover(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        tipo: app_commands.Choice[str]
    ):
        if not interaction.user.guild_permissions.manage_roles and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Permissão Negada", "Apenas mestres e administradores podem promover profissionais."),
                ephemeral=True
            )
            return

        prof_data = await db.get_member_professions(membro.id, interaction.guild_id)
        if not prof_data:
            await interaction.response.send_message(
                embed=warning_embed("Sem Profissão", f"{membro.mention} não possui profissões cadastradas."),
                ephemeral=True
            )
            return

        tipo_val = tipo.value
        prof_nome = prof_data.get("gathering_prof") if tipo_val == "gathering" else prof_data.get("crafting_prof")
        cur_level = prof_data.get("gathering_level" if tipo_val == "gathering" else "crafting_level", "Novato")

        if not prof_nome:
            await interaction.response.send_message(
                embed=warning_embed("Profissão Inexistente", f"{membro.mention} não possui profissão de {tipo.name}."),
                ephemeral=True
            )
            return

        # Encontra o próximo nível
        cur_info = get_level_info(cur_level)
        cur_rank = cur_info["rank"]

        if cur_rank >= len(PROFESSION_LEVELS):
            await interaction.response.send_message(
                embed=warning_embed(
                    "Nível Máximo Atingido!",
                    f"{membro.mention} já alcançou o nível supremo de 🟡 **Mestre** em `{prof_nome}`!"
                ),
                ephemeral=True
            )
            return

        next_lvl = PROFESSION_LEVELS[cur_rank]  # próximo elemento

        await db.set_member_profession_level(membro.id, interaction.guild_id, tipo_val, next_lvl["name"])
        await sync_member_level_roles(interaction.guild, membro, next_lvl["name"])

        embed = success_embed(
            "🎉 Promoção de Maestria Concedida!",
            f"👤 **Trabalhador:** {membro.mention}\n"
            f"⚒️ **Ofício:** `{prof_nome}` ({tipo.name})\n"
            f"📈 **Evolução:** {cur_info['emoji']} `{cur_info['name']}` ➔ {next_lvl['emoji']} **{next_lvl['name']}**\n"
            f"📊 **Maestria:** `{next_lvl['bar']}`\n"
            f"🎖️ **Cargo Discord:** `{next_lvl['name']}`"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="minhas_profissoes",
        description="Exibe as profissões ativas e o nível de maestria do seu personagem."
    )
    async def minhas_profissoes(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prof_data = await db.get_member_professions(interaction.user.id, interaction.guild_id)

        gathering = prof_data.get("gathering_prof") if prof_data else None
        g_level = prof_data.get("gathering_level", "Novato") if prof_data else "Novato"
        g_info = get_level_info(g_level)

        crafting = prof_data.get("crafting_prof") if prof_data else None
        c_level = prof_data.get("crafting_level", "Novato") if prof_data else "Novato"
        c_info = get_level_info(c_level)

        embed = clan_embed(
            f"⚒️ Ofícios & Maestria de {interaction.user.display_name}",
            "Suas qualificações profissionais na cidade de Riften:\n───────────────────────────"
        )

        if gathering:
            embed.add_field(
                name="🌿 Profissão de Coleta",
                value=(
                    f"**{gathering}**\n"
                    f"Grau: {g_info['emoji']} **{g_info['name']}**\n"
                    f"`{g_info['bar']}`"
                ),
                inline=True
            )
        else:
            embed.add_field(name="🌿 Profissão de Coleta", value="*Nenhuma selecionada*", inline=True)

        if crafting:
            embed.add_field(
                name="🔨 Profissão de Artesanato",
                value=(
                    f"**{crafting}**\n"
                    f"Grau: {c_info['emoji']} **{c_info['name']}**\n"
                    f"`{c_info['bar']}`"
                ),
                inline=True
            )
        else:
            embed.add_field(name="🔨 Profissão de Artesanato", value="*Nenhuma selecionada*", inline=True)

        embed.add_field(
            name="📜 Hierarquia de Níveis",
            value="⚪ `Novato` ➔ 🟢 `Aprendiz` ➔ 🔵 `Adepto` ➔ 🟣 `Especialista` ➔ 🟡 `Mestre`",
            inline=False
        )

        if interaction.user.display_avatar:
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ProfessionsCog(bot))
