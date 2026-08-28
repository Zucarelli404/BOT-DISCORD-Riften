"""
Cog de Gestão de Profissões (Coleta & Artesanato) para o Bot Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_CLAN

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

        # 2. Sincroniza Cargos no Discord (remove profissão de coleta anterior e adiciona nova)
        gathering_names = [p["name"] for p in GATHERING_PROFESSIONS]
        removed_roles = []
        for r in member.roles:
            if r.name in gathering_names and r.name != selected_prof:
                try:
                    await member.remove_roles(r, reason="Troca de profissão de coleta")
                    removed_roles.append(r.name)
                except discord.Forbidden:
                    pass

        # Adiciona o cargo novo se existir no servidor
        target_role = discord.utils.get(guild.roles, name=selected_prof)
        role_added = False
        if target_role:
            try:
                await member.add_roles(target_role, reason="Seleção de profissão de coleta")
                role_added = True
            except discord.Forbidden:
                pass

        embed = success_embed(
            "Profissão de Coleta Definida!",
            f"👤 **Membro:** {member.mention}\n"
            f"🌿 **Nova Profissão de Coleta:** `{selected_prof}`\n"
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

        embed = success_embed(
            "Profissão de Artesanato Definida!",
            f"👤 **Comerciante / Artesão:** {member.mention}\n"
            f"🔨 **Especialidade:** `{selected_prof}`\n"
            f"🎖️ **Cargo Discord:** {target_role.mention if role_added else '*Cargo não criado no servidor*'}\n\n"
            f"💰 *Compre matérias-primas dos coletores e venda seus itens manufaturados no mercado!*"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class ProfessionsPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)
        self.add_item(GatheringSelect())
        self.add_item(CraftingSelect())


class ProfessionsCog(commands.Cog, name="Profissões"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="criar_cargos_profissoes", description="Cria automaticamente no Discord todos os cargos de Coleta e Artesanato.")
    @app_commands.checks.has_permissions(administrator=True)
    async def criar_cargos_profissoes(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        created = []
        already_exists = []

        # Cor verde suave para Coleta e cor ouro/bronze para Artesanato
        color_gathering = discord.Color.from_rgb(106, 176, 76)
        color_crafting = discord.Color.from_rgb(230, 126, 34)

        all_profs = [(p, color_gathering) for p in GATHERING_PROFESSIONS] + [(p, color_crafting) for p in CRAFTING_PROFESSIONS]

        for prof, color in all_profs:
            name = prof["name"]
            existing = discord.utils.get(guild.roles, name=name)
            if existing:
                already_exists.append(name)
            else:
                try:
                    role = await guild.create_role(
                        name=name,
                        color=color,
                        reason="Criação automática de cargos de profissões de Riften"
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

        embed = success_embed("Cargos de Profissões Configurados!", "\n\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="painel_profissoes", description="Envia o painel interativo com menus para membros escolherem suas profissões.")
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
            "Declare suas habilidades e especialidades profissionais na cidade:\n\n"
            "🌿 **Profissões de Coleta:** Colete matérias-primas e venda aos comerciantes.\n"
            "🔨 **Profissões de Artesanato:** Manufature itens, armas, joias e consumíveis para o mercado.\n\n"
            "👇 *Selecione sua Profissão de Coleta e Artesanato nos menus abaixo:*"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"⚒️ {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/1046/1046857.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Economia & Ofícios", icon_url=interaction.guild.icon.url)

        view = ProfessionsPanelView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(embed=success_embed("Painel Enviado!", "O painel de profissões foi publicado com sucesso no canal."), ephemeral=True)

    @app_commands.command(name="minhas_profissoes", description="Exibe as profissões ativas do seu personagem.")
    async def minhas_profissoes(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        prof_data = await db.get_member_professions(interaction.user.id, interaction.guild_id)

        gathering = prof_data.get("gathering_prof") if prof_data else None
        crafting = prof_data.get("crafting_prof") if prof_data else None

        embed = clan_embed(
            f"⚒️ Ofícios de {interaction.user.display_name}",
            "Suas profissões registradas na cidade de Riften:\n───────────────────────────"
        )
        embed.add_field(name="🌿 Profissão de Coleta", value=f"`{gathering}`" if gathering else "*Nenhuma selecionada*", inline=True)
        embed.add_field(name="🔨 Profissão de Artesanato", value=f"`{crafting}`" if crafting else "*Nenhuma selecionada*", inline=True)

        if interaction.user.display_avatar:
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

        await interaction.followup.send(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(ProfessionsCog(bot))
