"""
Cog de Gestão de Clãs & Casas Nobres de Riften.
Permite fundação de Casas Nobres/Clãs, escolha de foco (Mercenário, Comércio, Militar, etc.),
cofre próprio, hierarquia nobiliárquica, gestão de membros e missões.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List, Dict
from datetime import datetime, timezone
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_CLAN


CLAN_FOCUS_LIST = [
    "Mercenário",
    "Comércio",
    "Militar",
    "Produção & Artesanato",
    "Diplomacia & Nobreza",
    "Submundo & Sombras"
]

FOCUS_EMOJIS = {
    "Mercenário": "🗡️",
    "Comércio": "💰",
    "Militar": "⚔️",
    "Produção & Artesanato": "🔨",
    "Diplomacia & Nobreza": "👑",
    "Submundo & Sombras": "🗝️"
}


# ==============================================================================
# MODALS & VIEWS INTERATIVAS DO CLÃ
# ==============================================================================
class ClanRegisterModal(discord.ui.Modal, title="🏰 Fundação de Casa Nobre / Clã"):
    nome = discord.ui.TextInput(
        label="Nome da Casa Nobre / Clã",
        placeholder="Ex: Casa Blackthorne, Guilda dos Corvos",
        min_length=3,
        max_length=32,
        required=True
    )
    tag = discord.ui.TextInput(
        label="Tag Curta da Casa (Opcional)",
        placeholder="Ex: BLCK, CORVO, LOBO",
        max_length=6,
        required=False
    )
    foco = discord.ui.TextInput(
        label="Foco de Atuação",
        placeholder="Mercenário, Comércio, Militar, Produção, Diplomacia ou Submundo",
        default="Comércio",
        max_length=30,
        required=True
    )
    lema = discord.ui.TextInput(
        label="Lema de Honra da Casa",
        placeholder="Ex: Pela glória e honra de nossa bandeira.",
        default="Pela glória e honra de nossa bandeira.",
        max_length=100,
        required=False
    )
    descricao = discord.ui.TextInput(
        label="História / Apresentação (Opcional)",
        placeholder="Breve história da sua linhagem ou objetivos em Riften...",
        style=discord.TextStyle.paragraph,
        max_length=500,
        required=False
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild

        # 1. Verifica se o usuário já lidera ou faz parte de um clã
        user_clan = await db.get_user_clan(guild.id, interaction.user.id)
        if user_clan:
            return await interaction.followup.send(
                embed=error_embed(
                    "Já Possui Clã",
                    f"Você já é afiliado à Casa **{user_clan['name']}** (`{user_clan['clan_role']}`). Deixe seu clã atual antes de fundar um novo."
                ),
                ephemeral=True
            )

        # 2. Normaliza e valida o foco
        clean_foco = self.foco.value.strip()
        matched_focus = "Comércio"
        for f in CLAN_FOCUS_LIST:
            if clean_foco.lower() in f.lower() or f.lower() in clean_foco.lower():
                matched_focus = f
                break

        # 3. Verifica se o nome já existe
        existing = await db.get_clan_by_name(guild.id, self.nome.value.strip())
        if existing:
            return await interaction.followup.send(
                embed=error_embed("Nome em Uso", f"Já existe uma Casa Nobre ou Clã com o nome **{self.nome.value.strip()}** em Riften."),
                ephemeral=True
            )

        # 4. Garante registro de personagem do criador
        member_data = await db.get_clan_member(interaction.user.id, guild.id)
        if not member_data:
            await db.register_or_update_clan_member(
                user_id=interaction.user.id,
                guild_id=guild.id,
                char_name=interaction.user.display_name,
                rank_name="Líder"
            )

        # 5. Cria o cargo no Discord
        role_id = None
        tag_val = self.tag.value.strip().upper() if self.tag.value else ""
        tag_str = f"[{tag_val}] " if tag_val else ""
        try:
            clan_role = await guild.create_role(
                name=f"{tag_str}{self.nome.value.strip()}"[:32],
                hoist=True,
                mentionable=True,
                reason=f"Fundação da Casa Nobre {self.nome.value.strip()} por {interaction.user.name}"
            )
            role_id = clan_role.id
            await interaction.user.add_roles(clan_role, reason="Líder Fundador do Clã")
        except discord.Forbidden:
            pass

        # 6. Salva no banco de dados
        clan_id = await db.create_clan(
            guild_id=guild.id,
            name=self.nome.value.strip(),
            leader_id=interaction.user.id,
            focus=matched_focus,
            motto=self.lema.value.strip() if self.lema.value else "Pela glória e honra de nossa bandeira.",
            tag=tag_val,
            description=self.descricao.value.strip() if self.descricao.value else "",
            role_id=role_id
        )

        f_emoji = FOCUS_EMOJIS.get(matched_focus, "🛡️")

        embed = success_embed(
            f"🏰 Casa Nobre Fundada: {self.nome.value.strip()}!",
            f"Parabéns, Patriarca {interaction.user.mention}!\nSua Casa Nobre foi oficialmente registrada nos arquivos de Riften!\n\n"
            f"👑 **Líder:** {interaction.user.mention}\n"
            f"{f_emoji} **Foco da Casa:** `{matched_focus}`\n"
            f"🏷️ **Tag Nobre:** `{tag_val or 'Nenhuma'}`\n"
            f"📜 **Lema de Honra:** *\"{self.lema.value.strip() or 'Pela glória e honra de nossa bandeira.'}\"*\n"
            f"🛡️ **Cargo do Clã:** {f'<@&{role_id}>' if role_id else '*Sem permissão para criar cargo*'}\n\n"
            f"👉 Use o botão **Meu Clã & Gestão** no painel para gerenciar e recrutar integrantes!"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class ClanMottoModal(discord.ui.Modal, title="✏️ Atualizar Lema da Casa"):
    def __init__(self, clan_id: int):
        super().__init__()
        self.clan_id = clan_id

    novo_lema = discord.ui.TextInput(
        label="Novo Lema de Honra",
        placeholder="Ex: Muralhas não recuam. Riften forja lendas.",
        min_length=3,
        max_length=100,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        await db.update_clan_motto(self.clan_id, self.novo_lema.value.strip())
        await interaction.followup.send(
            embed=success_embed("Lema Atualizado!", f"O lema da Casa Nobre foi alterado para:\n*\"{self.novo_lema.value.strip()}\"*"),
            ephemeral=True
        )


class ClanInviteModal(discord.ui.Modal, title="🤝 Convidar para o Clã"):
    def __init__(self, clan: Dict):
        super().__init__()
        self.clan = clan

    alvo = discord.ui.TextInput(
        label="ID, Menção ou Nome do Jogador",
        placeholder="Ex: @Jogador ou ID numérico do Discord",
        min_length=2,
        max_length=40,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        val = self.alvo.value.strip()

        target_member = None
        digits = "".join(filter(str.isdigit, val))
        if digits:
            target_member = guild.get_member(int(digits))
        if not target_member:
            clean_name = val.replace("@", "").lower()
            for m in guild.members:
                if m.name.lower() == clean_name or m.display_name.lower() == clean_name:
                    target_member = m
                    break

        if not target_member or target_member.bot or target_member.id == interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Membro Inválido", "Não foi possível encontrar este jogador no servidor ou você tentou convidar a si mesmo."),
                ephemeral=True
            )

        target_clan = await db.get_user_clan(guild.id, target_member.id)
        if target_clan:
            return await interaction.followup.send(
                embed=warning_embed("Já Possui Clã", f"{target_member.mention} já faz parte da Casa **{target_clan['name']}**."),
                ephemeral=True
            )

        f_emoji = FOCUS_EMOJIS.get(self.clan["focus"], "🛡️")
        invite_embed = clan_embed(
            f"📜 Convite Nobre de Ingresso: {self.clan['name']}",
            f"Saudações, {target_member.mention}!\n\n"
            f"Você recebeu um convite oficial de {interaction.user.mention} para ingressar na Casa Nobre **{self.clan['name']}**!\n\n"
            f"{f_emoji} **Foco:** `{self.clan['focus']}`\n"
            f"👑 **Líder:** <@{self.clan['leader_id']}>\n"
            f"📜 **Lema:** *\"{self.clan['motto']}\"*\n\n"
            f"Deseja aceitar o juramento e fazer parte deste clã?"
        )
        view = ClanInviteView(self.clan["clan_id"], self.clan["name"], interaction.user, target_member)
        await interaction.channel.send(content=target_member.mention, embed=invite_embed, view=view)
        await interaction.followup.send(
            embed=success_embed("Convite Enviado!", f"O convite para {target_member.mention} foi publicado neste canal."),
            ephemeral=True
        )


class ClanManagementSubView(discord.ui.View):
    """Sub-painel com ações de gerenciamento da Casa Nobre."""
    def __init__(self, clan: Dict, user_id: int):
        super().__init__(timeout=180)
        self.clan = clan
        self.user_id = user_id

    @discord.ui.button(label="Convidar Jogador", style=discord.ButtonStyle.success, emoji="🤝")
    async def invite_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.clan["leader_id"] != interaction.user.id and self.clan.get("clan_role") not in ["Líder", "Nobre", "Oficial"]:
            return await interaction.response.send_message("❌ Apenas Líderes e Oficiais podem convidar novos integrantes.", ephemeral=True)
        await interaction.response.send_modal(ClanInviteModal(self.clan))

    @discord.ui.button(label="Alterar Lema", style=discord.ButtonStyle.primary, emoji="✏️")
    async def motto_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if self.clan["leader_id"] != interaction.user.id:
            return await interaction.response.send_message("❌ Apenas o Patriarca/Líder pode alterar o lema da Casa.", ephemeral=True)
        await interaction.response.send_modal(ClanMottoModal(self.clan["clan_id"]))

    @discord.ui.button(label="Ver Todos os Membros", style=discord.ButtonStyle.secondary, emoji="📜")
    async def members_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        members = await db.get_clan_members_list(self.clan["clan_id"])
        if not members:
            return await interaction.followup.send("Nenhum membro encontrado.", ephemeral=True)

        lines = [f"• <@{m['user_id']}> (`{m['char_name']}`) — **{m.get('clan_role', 'Membro')}**" for m in members]
        embed = clan_embed(
            f"📜 Efetivo da Casa — {self.clan['name']} ({len(members)})",
            "\n".join(lines)
        )
        await interaction.followup.send(embed=embed, ephemeral=True)


class ClanManagementPanelView(discord.ui.View):
    """View persistente do Painel Principal de Registro e Gestão de Clãs."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fundar Casa Nobre", style=discord.ButtonStyle.success, emoji="👑", custom_id="clan_panel:register")
    async def register_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClanRegisterModal())

    @discord.ui.button(label="Meu Clã & Gestão", style=discord.ButtonStyle.primary, emoji="🏰", custom_id="clan_panel:my_clan")
    async def my_clan_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not clan:
            return await interaction.followup.send(
                embed=warning_embed(
                    "Sem Casa Nobre",
                    "Você ainda não pertence a nenhuma Casa Nobre ou Clã!\nUse o botão **👑 Fundar Casa Nobre** para criar a sua ou peça um convite a um líder."
                ),
                ephemeral=True
            )

        members = await db.get_clan_members_list(clan["clan_id"])
        leader = interaction.guild.get_member(clan["leader_id"])
        f_emoji = FOCUS_EMOJIS.get(clan["focus"], "🛡️")
        tag_str = f" [{clan['tag']}]" if clan.get("tag") else ""

        embed = clan_embed(
            f"🏰 Painel da Casa Nobre — {clan['name']}{tag_str}",
            f"*\"{clan['motto'] or 'Pela honra de nossa bandeira.'}\"*\n───────────────────────────"
        )
        embed.add_field(name="👑 Líder / Patriarca", value=leader.mention if leader else f"`ID: {clan['leader_id']}`", inline=True)
        embed.add_field(name=f"{f_emoji} Foco de Atuação", value=f"**{clan['focus']}**", inline=True)
        embed.add_field(name="🎖️ Seu Cargo no Clã", value=f"**{clan.get('clan_role', 'Membro')}**", inline=True)
        embed.add_field(name="👥 Total de Integrantes", value=f"**{len(members)}** membros ativos", inline=True)
        embed.add_field(name="🏆 Nível de Influência", value=f"Nível **{clan['level']}**", inline=True)
        embed.add_field(name="📅 Fundado em", value=f"`{str(clan['created_at'])[:10]}`", inline=True)

        if members:
            m_lines = [f"• <@{m['user_id']}> (`{m['char_name']}`) — *{m.get('clan_role', 'Membro')}*" for m in members[:6]]
            if len(members) > 6:
                m_lines.append(f"*...e mais {len(members) - 6} integrantes*")
            embed.add_field(name="📜 Principais Integrantes", value="\n".join(m_lines), inline=False)

        view = ClanManagementSubView(clan, interaction.user.id)
        await interaction.followup.send(embed=embed, view=view, ephemeral=True)

    @discord.ui.button(label="Livro de Linhagens", style=discord.ButtonStyle.secondary, emoji="📜", custom_id="clan_panel:list_all")
    async def list_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        clans = await db.get_all_clans(interaction.guild_id)
        if not clans:
            return await interaction.followup.send(
                embed=clan_embed("Casas Nobres de Riften", "Nenhum Clã ou Casa Nobre registrada no feudo ainda."),
                ephemeral=True
            )

        embed = clan_embed(
            "🏰 Livro de Linhagens — Casas Nobres de Riften",
            f"Casas registradas e ordens ativas no feudo:\n───────────────────────────"
        )
        for c in clans:
            f_emoji = FOCUS_EMOJIS.get(c["focus"], "🛡️")
            tag_str = f" `[{c['tag']}]`" if c.get("tag") else ""
            embed.add_field(
                name=f"👑 {c['name']}{tag_str} (Nv. {c['level']})",
                value=(
                    f"{f_emoji} **Foco:** `{c['focus']}`\n"
                    f"👤 **Líder:** <@{c['leader_id']}>\n"
                    f"👥 **Integrantes:** `{c.get('member_count', 1)}` membros\n"
                    f"📜 *\"{c['motto'] or 'Sem lema'}\"*"
                ),
                inline=True
            )
        embed.set_footer(text="Quartel Nobre de Riften • Use 'Meu Clã' para gerenciar o seu")
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Deixar Clã", style=discord.ButtonStyle.danger, emoji="🚪", custom_id="clan_panel:leave")
    async def leave_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not clan:
            return await interaction.followup.send(
                embed=warning_embed("Sem Clã", "Você não pertence a nenhuma Casa Nobre."),
                ephemeral=True
            )

        if clan["leader_id"] == interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Líder não pode sair", "Você é o Patriarca/Líder desta Casa Nobre. Use `/cla_expulsar` ou passe a liderança antes de sair."),
                ephemeral=True
            )

        await db.leave_clan(interaction.user.id, interaction.guild_id)
        if clan.get("role_id"):
            role = interaction.guild.get_role(clan["role_id"])
            if role and role in interaction.user.roles:
                try:
                    await interaction.user.remove_roles(role, reason="Deixou o clã pelo painel")
                except discord.Forbidden:
                    pass

        await interaction.followup.send(
            embed=success_embed("Desvinculado", f"Você deixou a Casa Nobre **{clan['name']}** com sucesso."),
            ephemeral=True
        )


class ClanInviteView(discord.ui.View):
    """View enviada ao jogador quando ele é convidado para um Clã / Casa Nobre."""
    def __init__(self, clan_id: int, clan_name: str, inviter: discord.Member, target: discord.Member):
        super().__init__(timeout=120)
        self.clan_id = clan_id
        self.clan_name = clan_name
        self.inviter = inviter
        self.target = target

    @discord.ui.button(label="Aceitar Convite", style=discord.ButtonStyle.success, emoji="🤝")
    async def accept_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.target.id:
            return await interaction.response.send_message("❌ Apenas o jogador convidado pode aceitar!", ephemeral=True)

        await interaction.response.defer()

        # Verifica se o jogador já está em outro clã
        user_clan = await db.get_user_clan(interaction.guild_id, self.target.id)
        if user_clan:
            return await interaction.followup.send(
                embed=warning_embed("Já Possui Clã", f"Você já é membro de **{user_clan['name']}**. Saia dele primeiro para ingressar em outro."),
                ephemeral=True
            )

        # Garante registro prévio do membro
        member_data = await db.get_clan_member(self.target.id, interaction.guild_id)
        if not member_data:
            await db.register_or_update_clan_member(
                user_id=self.target.id,
                guild_id=interaction.guild_id,
                char_name=self.target.display_name,
                rank_name="Membro"
            )

        await db.join_clan(self.clan_id, self.target.id, interaction.guild_id, clan_role="Membro")

        # Atribui cargo do clã se configurado
        clan = await db.get_clan(self.clan_id)
        if clan and clan.get("role_id"):
            role = interaction.guild.get_role(clan["role_id"])
            if role:
                try:
                    await self.target.add_roles(role, reason=f"Ingressou no clã {self.clan_name}")
                except discord.Forbidden:
                    pass

        embed = success_embed(
            "Bem-vindo ao Clã! 🏰",
            f"🎉 {self.target.mention} agora é oficialmente membro da Casa Nobre **{self.clan_name}**!"
        )
        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.followup.send(embed=embed)

    @discord.ui.button(label="Recusar", style=discord.ButtonStyle.danger, emoji="✖️")
    async def decline_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if interaction.user.id != self.target.id:
            return await interaction.response.send_message("❌ Apenas o jogador convidado pode recusar!", ephemeral=True)

        for item in self.children:
            item.disabled = True
        await interaction.message.edit(view=self)
        await interaction.response.send_message(f"❌ {self.target.mention} recusou o convite para a Casa Nobre **{self.clan_name}**.")


class EventAttendanceView(discord.ui.View):
    """View persistente para confirmação de presença em missões e chamadas de clã."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Confirmar Presença", style=discord.ButtonStyle.success, emoji="⚔️", custom_id="event:confirm")
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        event = await db.get_event_by_message(interaction.message.id)
        if not event:
            return await interaction.followup.send("❌ Missão não encontrada ou já encerrada.", ephemeral=True)

        await db.set_event_attendance(event["event_id"], interaction.user.id, interaction.guild_id, "confirmed")
        
        # Atualiza embed com nova contagem
        attendees = await db.get_event_attendance(event["event_id"])
        confirmed = [a for a in attendees if a["status"] == "confirmed"]

        embed = interaction.message.embeds[0]
        c_lines = [f"• <@{c['user_id']}>" for c in confirmed]
        for idx, field in enumerate(embed.fields):
            if "Confirmados" in field.name:
                embed.set_field_at(idx, name=f"✅ Confirmados ({len(confirmed)})", value="\n".join(c_lines) if c_lines else "*Nenhum soldado confirmado.*", inline=False)
                break

        await interaction.message.edit(embed=embed)
        await interaction.followup.send("✅ Sua presença na missão foi confirmada com sucesso!", ephemeral=True)

    @discord.ui.button(label="Não Poderei Ir", style=discord.ButtonStyle.secondary, emoji="🛡️", custom_id="event:absent")
    async def absent_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        event = await db.get_event_by_message(interaction.message.id)
        if not event:
            return await interaction.followup.send("❌ Missão não encontrada ou já encerrada.", ephemeral=True)

        await db.set_event_attendance(event["event_id"], interaction.user.id, interaction.guild_id, "absent")
        await interaction.followup.send("ℹ️ Sua ausência foi registrada na escala.", ephemeral=True)


class ClanRPG(commands.Cog, name="Gestão de Clã & Nobres"):
    """Módulo completo para criação de Clãs, Casas Nobres, Focos de Atuação, Cofres e Hierarquias."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ----------------------------------------------------
    # CRIAÇÃO DE CLÃ / CASA NOBRE
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_criar",
        description="Funda um novo Clã ou Casa Nobre em Riften com especialização e lema próprio."
    )
    @app_commands.describe(
        nome="Nome oficial do Clã ou Casa Nobre (ex: Casa Blackthrone, Guilda dos Corvos)",
        foco="Especialização do Clã (Mercenário, Comércio, Militar, Produção, etc.)",
        tag="Tag curta do Clã (ex: [BLCK], [MERC])",
        lema="Lema de honra da Casa Nobre"
    )
    @app_commands.choices(
        foco=[
            app_commands.Choice(name="🗡️ Mercenário (Contratos, escoltas e caças)", value="Mercenário"),
            app_commands.Choice(name="💰 Comércio (Rotas, lojas e monopólios)", value="Comércio"),
            app_commands.Choice(name="⚔️ Militar (Força bélica, tática e defesa)", value="Militar"),
            app_commands.Choice(name="🔨 Produção & Artesanato (Manufatura e forja)", value="Produção & Artesanato"),
            app_commands.Choice(name="👑 Diplomacia & Nobreza (Influência e política)", value="Diplomacia & Nobreza"),
            app_commands.Choice(name="🗝️ Submundo & Sombras (Operações clandestinas)", value="Submundo & Sombras"),
        ]
    )
    async def cla_criar(
        self,
        interaction: discord.Interaction,
        nome: str,
        foco: app_commands.Choice[str],
        tag: Optional[str] = "",
        lema: Optional[str] = "Pela glória e honra de nossa bandeira."
    ):
        await interaction.response.defer()

        # 1. Verifica se o usuário já lidera ou faz parte de um clã
        user_clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if user_clan:
            return await interaction.followup.send(
                embed=error_embed(
                    "Já Possui Clã",
                    f"Você já é afiliado ao clã **{user_clan['name']}** (`{user_clan['clan_role']}`). Deixe seu clã atual antes de fundar um novo."
                ),
                ephemeral=True
            )

        # 2. Verifica se o nome já existe no servidor
        existing = await db.get_clan_by_name(interaction.guild_id, nome)
        if existing:
            return await interaction.followup.send(
                embed=error_embed("Nome em Uso", f"Já existe uma Casa Nobre ou Clã com o nome **{nome}** em Riften."),
                ephemeral=True
            )

        # 3. Garante registro de personagem do criador
        member_data = await db.get_clan_member(interaction.user.id, interaction.guild_id)
        if not member_data:
            await db.register_or_update_clan_member(
                user_id=interaction.user.id,
                guild_id=interaction.guild_id,
                char_name=interaction.user.display_name,
                rank_name="Líder"
            )

        # 4. Tenta criar o cargo do clã no Discord
        role_id = None
        tag_str = f"[{tag}] " if tag else ""
        try:
            clan_role = await interaction.guild.create_role(
                name=f"{tag_str}{nome}"[:32],
                hoist=True,
                mentionable=True,
                reason=f"Fundação do clã {nome} por {interaction.user.name}"
            )
            role_id = clan_role.id
            await interaction.user.add_roles(clan_role, reason="Líder Fundador do Clã")
        except discord.Forbidden:
            pass

        # 5. Salva no banco de dados
        clan_id = await db.create_clan(
            guild_id=interaction.guild_id,
            name=nome,
            leader_id=interaction.user.id,
            focus=foco.value,
            motto=lema,
            tag=tag,
            role_id=role_id
        )

        f_emoji = FOCUS_EMOJIS.get(foco.value, "🛡️")

        embed = clan_embed(
            f"🏰 Nova Casa Nobre Fundada: {nome}!",
            f"Por decreto oficial, uma nova ordem foi estabelecida no feudo de Riften!\n\n"
            f"👑 **Líder / Patriarca:** {interaction.user.mention}\n"
            f"{f_emoji} **Foco da Casa:** `{foco.value}`\n"
            f"🏷️ **Tag Nobre:** `{tag or 'Nenhuma'}`\n"
            f"📜 **Lema de Honra:** *\"{lema}\"*\n"
            f"💰 **Cofre Inicial:** `0 moedas`\n\n"
            f"👉 Use `/cla_painel` para gerenciar sua casa nobre e convidar novos integrantes!"
        )
        if interaction.user.display_avatar:
            embed.set_thumbnail(url=interaction.user.display_avatar.url)

        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # PAINEL DA CASA NOBRE / CLÃ
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_painel",
        description="Exibe o Painel Geral da sua Casa Nobre / Clã com saldo, foco, membros e lema."
    )
    @app_commands.describe(nome="Nome do clã (opcional, padrão: o seu próprio clã)")
    async def cla_painel(self, interaction: discord.Interaction, nome: Optional[str] = None):
        await interaction.response.defer()

        if nome:
            clan = await db.get_clan_by_name(interaction.guild_id, nome)
        else:
            clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)

        if not clan:
            return await interaction.followup.send(
                embed=warning_embed(
                    "Clã Não Encontrado",
                    "Você ainda não pertence a nenhuma Casa Nobre. Funde a sua com `/cla_criar` ou peça convite a um líder!"
                ),
                ephemeral=True
            )

        members = await db.get_clan_members_list(clan["clan_id"])
        leader = interaction.guild.get_member(clan["leader_id"])
        f_emoji = FOCUS_EMOJIS.get(clan["focus"], "🛡️")
        tag_str = f" [{clan['tag']}]" if clan.get("tag") else ""

        embed = clan_embed(
            f"🏰 Casa Nobre — {clan['name']}{tag_str}",
            f"*\"{clan['motto'] or 'Pela honra de nossa bandeira.'}\"*\n───────────────────────────"
        )
        embed.add_field(name="👑 Líder / Patriarca", value=leader.mention if leader else f"`ID: {clan['leader_id']}`", inline=True)
        embed.add_field(name=f"{f_emoji} Foco de Atuação", value=f"**{clan['focus']}**", inline=True)
        embed.add_field(name="👥 Integrantes", value=f"**{len(members)}** membros ativos", inline=True)
        embed.add_field(name="🏆 Nível de Influência", value=f"Nível **{clan['level']}**", inline=True)
        embed.add_field(name="📅 Fundado em", value=f"`{str(clan['created_at'])[:10]}`", inline=True)

        if members:
            m_lines = []
            for m in members[:10]:
                m_lines.append(f"• <@{m['user_id']}> (`{m['char_name']}`) — *{m.get('clan_role', 'Membro')}*")
            if len(members) > 10:
                m_lines.append(f"*...e mais {len(members) - 10} integrantes*")
            embed.add_field(name="📜 Quadro de Membros", value="\n".join(m_lines), inline=False)

        # Propriedades Comerciais da Casa
        clan_shops = await db.get_clan_shops(clan["clan_id"], interaction.guild_id)
        if clan_shops:
            s_lines = [
                f"• **#{s['shop_id']} {s['name']}** (`{s['category']}`) — Caixa: `{s['balance']:,} moedas`"
                for s in clan_shops[:5]
            ]
            if len(clan_shops) > 5:
                s_lines.append(f"*...e mais {len(clan_shops) - 5} estabelecimentos*")
            embed.add_field(name=f"🏪 Domínios Comerciais ({len(clan_shops)})", value="\n".join(s_lines), inline=False)

        embed.set_footer(text="Use /cla_lojas para ver os comércios da Casa • /cla_convidar para recrutar")
        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # CONVITE, ENTRADA E SAÍDA DE MEMBROS
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_convidar",
        description="[Líder/Oficial] Convida um jogador para fazer parte da sua Casa Nobre / Clã."
    )
    @app_commands.describe(membro="Jogador a ser convidado")
    async def cla_convidar(self, interaction: discord.Interaction, membro: discord.Member):
        await interaction.response.defer()

        if membro.bot or membro.id == interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Inválido", "Você não pode convidar bots ou a si mesmo."),
                ephemeral=True
            )

        clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not clan:
            return await interaction.followup.send(
                embed=error_embed("Sem Clã", "Você precisa pertencer a uma Casa Nobre para convidar alguém."),
                ephemeral=True
            )

        # Apenas Líderes e Nobres/Oficiais podem convidar
        if clan["leader_id"] != interaction.user.id and clan.get("clan_role") not in ["Líder", "Nobre", "Comandante", "Oficial"]:
            return await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", "Apenas o Líder ou Oficiais da Casa Nobre podem enviar convites!"),
                ephemeral=True
            )

        target_clan = await db.get_user_clan(interaction.guild_id, membro.id)
        if target_clan:
            return await interaction.followup.send(
                embed=warning_embed("Já Possui Clã", f"{membro.mention} já faz parte da Casa **{target_clan['name']}**."),
                ephemeral=True
            )

        f_emoji = FOCUS_EMOJIS.get(clan["focus"], "🛡️")
        invite_embed = clan_embed(
            f"📜 Convite Nobre de Ingresso: {clan['name']}",
            f"Saudações, {membro.mention}!\n\n"
            f"Você recebeu um convite oficial de {interaction.user.mention} para ingressar na Casa Nobre **{clan['name']}**!\n\n"
            f"{f_emoji} **Foco:** `{clan['focus']}`\n"
            f"👑 **Líder:** <@{clan['leader_id']}>\n"
            f"📜 **Lema:** *\"{clan['motto']}\"*\n\n"
            f"Deseja aceitar o juramento e fazer parte deste clã?"
        )

        view = ClanInviteView(clan["clan_id"], clan["name"], interaction.user, membro)
        await interaction.followup.send(content=membro.mention, embed=invite_embed, view=view)

    @app_commands.command(
        name="cla_sair",
        description="Abandona a sua Casa Nobre / Clã atual."
    )
    async def cla_sair(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not clan:
            return await interaction.followup.send(
                embed=warning_embed("Sem Clã", "Você não pertence a nenhuma Casa Nobre."),
                ephemeral=True
            )

        if clan["leader_id"] == interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Líder não pode sair", "Você é o Líder Supremo desta Casa Nobre. Transfira a liderança ou desfaça o clã."),
                ephemeral=True
            )

        await db.leave_clan(interaction.user.id, interaction.guild_id)

        # Remove cargo do clã se tiver
        if clan.get("role_id"):
            role = interaction.guild.get_role(clan["role_id"])
            if role and role in interaction.user.roles:
                try:
                    await interaction.user.remove_roles(role, reason="Saiu do clã")
                except discord.Forbidden:
                    pass

        await interaction.followup.send(
            embed=success_embed("Desvinculado", f"Você deixou a Casa Nobre **{clan['name']}** com sucesso."),
            ephemeral=True
        )

    @app_commands.command(
        name="cla_expulsar",
        description="[Líder] Remove um integrante da sua Casa Nobre / Clã."
    )
    @app_commands.describe(membro="Membro a ser expulso")
    async def cla_expulsar(self, interaction: discord.Interaction, membro: discord.Member):
        await interaction.response.defer()

        clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not clan or clan["leader_id"] != interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas o Líder da Casa Nobre pode expulsar membros."),
                ephemeral=True
            )

        if membro.id == interaction.user.id:
            return await interaction.followup.send(embed=error_embed("Erro", "Você não pode expulsar a si mesmo."), ephemeral=True)

        target_clan = await db.get_user_clan(interaction.guild_id, membro.id)
        if not target_clan or target_clan["clan_id"] != clan["clan_id"]:
            return await interaction.followup.send(
                embed=warning_embed("Não é Membro", f"{membro.mention} não pertence à sua Casa Nobre."),
                ephemeral=True
            )

        await db.leave_clan(membro.id, interaction.guild_id)

        if clan.get("role_id"):
            role = interaction.guild.get_role(clan["role_id"])
            if role and role in membro.roles:
                try:
                    await membro.remove_roles(role, reason="Expulso do clã pelo líder")
                except discord.Forbidden:
                    pass

        await interaction.followup.send(
            embed=warning_embed(
                "Expulsão Nobre",
                f"⚔️ {membro.mention} foi expulso da Casa Nobre **{clan['name']}** por decisão do Líder {interaction.user.mention}."
            )
        )

    # ----------------------------------------------------
    # LISTA DE CLÃS DO REINO
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_listar",
        description="Exibe o Livro de Linhagens com todos os Clãs e Casas Nobres de Riften."
    )
    async def cla_listar(self, interaction: discord.Interaction):
        await interaction.response.defer()

        clans = await db.get_all_clans(interaction.guild_id)
        if not clans:
            return await interaction.followup.send(
                embed=clan_embed("Casas Nobres de Riften", "Nenhum Clã ou Casa Nobre fundada no feudo ainda. Use `/cla_criar` para fundar a primeira!"),
                ephemeral=True
            )

        embed = clan_embed(
            "🏰 Livro de Linhagens — Casas Nobres & Clãs de Riften",
            f"Casas registradas e sua ordem de integrantes no feudo:\n───────────────────────────"
        )

        for c in clans:
            f_emoji = FOCUS_EMOJIS.get(c["focus"], "🛡️")
            tag_str = f" `[{c['tag']}]`" if c.get("tag") else ""
            embed.add_field(
                name=f"👑 {c['name']}{tag_str} (Nv. {c['level']})",
                value=(
                    f"{f_emoji} **Foco:** `{c['focus']}`\n"
                    f"👤 **Líder:** <@{c['leader_id']}>\n"
                    f"👥 **Integrantes:** `{c.get('member_count', 1)}` membros\n"
                    f"📜 *\"{c['motto'] or 'Sem lema'}\"*"
                ),
                inline=True
            )

        embed.set_footer(text="Quartel Nobre de Riften • Use /cla_painel para ver seu clã")
        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # FICHA COMPLETA DO PERSONAGEM / NOBRE
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_perfil",
        description="Exibe a ficha completa do personagem, incluindo Casa Nobre, Patente, Profissões e Honrarias."
    )
    @app_commands.describe(membro="Membro a ser consultado (padrão: você mesmo)")
    async def cla_perfil(self, interaction: discord.Interaction, membro: Optional[discord.Member] = None):
        await interaction.response.defer()
        target = membro or interaction.user

        member_data = await db.get_clan_member(target.id, interaction.guild_id)
        if not member_data:
            return await interaction.followup.send(
                embed=warning_embed(
                    "Ficha Não Encontrada",
                    f"{target.mention} ainda não está registrado. Use `/registrar` ou aliste-se nas boas-vindas!"
                ),
                ephemeral=True
            )

        # Busca dados do clã
        user_clan = await db.get_user_clan(interaction.guild_id, target.id)
        from cogs.guard_payroll import format_service_time
        tempo_servico = format_service_time(member_data.get("joined_at"))

        embed = clan_embed(
            f"📜 Ficha de Cidadão / Nobre — {member_data['char_name']}",
            f"Registro oficial de cidadania e títulos em **{interaction.guild.name}**\n───────────────────────────"
        )
        if target.display_avatar:
            embed.set_thumbnail(url=target.display_avatar.url)

        embed.add_field(name="🗡️ Personagem", value=f"`{member_data['char_name']}`", inline=True)
        embed.add_field(name="🎖️ Patente / Classe", value=f"`{member_data['rank_name']}`", inline=True)
        embed.add_field(name="⏱️ Tempo de Cidade/Guarda", value=f"`{tempo_servico}`", inline=True)

        if user_clan:
            f_emoji = FOCUS_EMOJIS.get(user_clan["focus"], "🛡️")
            embed.add_field(
                name="🏰 Casa Nobre / Clã",
                value=f"**{user_clan['name']}** *({user_clan.get('clan_role', 'Membro')})*\n{f_emoji} Foco: `{user_clan['focus']}`",
                inline=True
            )
        else:
            embed.add_field(name="🏰 Casa Nobre", value="*Sem afiliação nobiliárquica*", inline=True)

        embed.add_field(name="🏆 Presenças em Missões", value=f"`{member_data['attendance_count']}` eventos", inline=True)
        embed.add_field(name="📅 Data de Ingresso", value=f"`{str(member_data['joined_at'])[:10]}`", inline=True)

        # Profissão Única
        prof_data = await db.get_player_profession(target.id, interaction.guild_id)
        if prof_data and prof_data.get("profession"):
            p_name = prof_data["profession"]
            p_cat = prof_data.get("category", "Geral")
            embed.add_field(name="⚒️ Profissão Ativa", value=f"**{p_name}** `[{p_cat}]`", inline=True)
            if prof_data.get("lore"):
                embed.add_field(name="📜 História & Lore", value=f"*{prof_data['lore']}*", inline=False)
        elif member_data.get("notes"):
            embed.add_field(name="📜 Biografia / Anotações", value=member_data['notes'], inline=False)

        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # EVENTOS E MISSÕES DE CLÃ
    # ----------------------------------------------------
    @app_commands.command(
        name="evento_criar",
        description="Cria uma missão, chamada de combate ou evento com botões de presença para o Clã."
    )
    @app_commands.describe(
        titulo="Título da missão ou expedição",
        descricao="Detalhes da missão, horário e recompensas"
    )
    async def evento_criar(self, interaction: discord.Interaction, titulo: str, descricao: str):
        await interaction.response.defer()

        embed = clan_embed(
            f"⚔️ CHAMADA DE MISSÃO: {titulo}",
            f"{descricao}\n\n"
            f"👑 **Convocado por:** {interaction.user.mention}\n"
            f"📌 **Status:** `Ativo / Aguardando Tropas`\n"
            f"───────────────────────────\n"
            f"**✅ Confirmados (0):**\n*Nenhum soldado confirmado ainda.*"
        )
        view = EventAttendanceView()
        msg = await interaction.followup.send(embed=embed, view=view)

        await db.create_event(
            guild_id=interaction.guild_id,
            title=titulo,
            description=descricao,
            creator_id=interaction.user.id,
            channel_id=interaction.channel_id,
            message_id=msg.id
        )

    @app_commands.command(
        name="evento_fechar",
        description="Finaliza a missão e concede +1 presença no histórico de todos os confirmados."
    )
    @app_commands.describe(event_id="ID da missão a ser finalizada")
    async def evento_fechar(self, interaction: discord.Interaction, event_id: int):
        await interaction.response.defer()

        event = await db.get_event(event_id)
        if not event or event["guild_id"] != interaction.guild_id:
            return await interaction.followup.send(embed=error_embed("Não Encontrado", "Missão não encontrada."), ephemeral=True)

        await db.close_event(event_id)
        attendees = await db.get_event_attendance(event_id)
        confirmed = [a for a in attendees if a["status"] == "confirmed"]

        for c in confirmed:
            await db.increment_attendance(c["user_id"], interaction.guild_id)

        embed = success_embed(
            "Missão Concluída!",
            f"A missão **#{event_id} - {event['title']}** foi encerrada com sucesso!\n\n"
            f"🏆 **Combatentes Premiados ({len(confirmed)}):**\n" +
            (", ".join(f"<@{c['user_id']}>" for c in confirmed) if confirmed else "*Nenhum confirmado.*")
        )
        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # COMANDO: PUBLICAR PAINEL FIXO DE CLÃS & CASAS NOBRES
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_clas",
        description="[Admin] Publica o Painel Oficial de Registro e Gestão de Clãs / Casas Nobres."
    )
    @app_commands.describe(canal="Canal onde o painel fixo de clãs será postado")
    @app_commands.default_permissions(administrator=True)
    async def painel_clas(self, interaction: discord.Interaction, canal: Optional[discord.TextChannel] = None):
        target_channel = canal or interaction.channel

        embed = clan_embed(
            "🏰 LIVRO DE REGISTRO & CASAS NOBRES DE RIFTEN",
            "**\"Sob a bênção dos Nove e a autoridade dos Lordes, as muralhas acolhem aqueles que forjam sua própria história.\"**\n\n"
            "As famílias, ordens mercenárias, guildas de comércio e linhagens nobres de Riften são registradas e legitimadas neste cartório oficial.\n\n"
            "👑 **Fundação de Casa Nobre:** Funde sua ordem, defina seu foco de atuação, lema de honra e receba um cargo exclusivo no servidor.\n"
            "🏰 **Gestão & Membros:** Consulte seu clã, recrute novos combatentes e gerencie seus integrantes.\n"
            "📜 **Livro de Linhagens:** Consulte todas as Casas Nobres e Clãs ativos em Riften.\n\n"
            "*(Clique nos botões abaixo para fundar ou gerenciar sua Casa Nobre)*"
        )
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/942/942748.png")
        embed.set_footer(text="Riften Management Bot • Cartório de Linhagens & Casas Nobres")

        view = ClanManagementPanelView()
        try:
            await target_channel.send(embed=embed, view=view)
            await interaction.response.send_message(
                embed=success_embed("Painel de Clãs Publicado!", f"O painel de gestão de clãs foi fixado em {target_channel.mention}."),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=error_embed("Permissão Insuficiente", f"Não foi possível enviar a mensagem em {target_channel.mention}."),
                ephemeral=True
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(ClanRPG(bot))
