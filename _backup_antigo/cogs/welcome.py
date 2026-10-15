"""
Cog de Boas-Vindas, Registro de Membros, Seleção de Classes (Cidadão / Comerciante) e Sistema de Aprovação da Guarda por Capitães.
"""

import re
import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, Literal
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import (
    COLOR_DEFAULT, COLOR_SUCCESS, COLOR_ERROR, COLOR_CLAN,
    ROLE_ID_CIDADAO, ROLE_ID_GUARDA, ROLE_ID_CAPITAO, ROLE_ID_CAPITAO_REAL, ROLE_ID_GUARDA_REAL,
    ROLE_ID_LORDE_COMANDANTE, ROLE_ID_COMANDANTE, ROLE_ID_MESTRE_DE_ARMAS
)


class GuardApprovalView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _check_captain_permission(self, interaction: discord.Interaction) -> bool:
        """Verifica se o usuário que clicou é Oficial/Capitão/Comandante da Guarda ou Administrador."""
        if interaction.user.guild_permissions.administrator:
            return True

        settings = await db.get_guild_settings(interaction.guild_id) or {}
        role_capitao_id = settings.get("role_capitao_id")

        captain_role_ids = {
            ROLE_ID_LORDE_COMANDANTE,
            ROLE_ID_GUARDA_REAL,
            ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL,
            ROLE_ID_CAPITAO,
            ROLE_ID_MESTRE_DE_ARMAS
        }
        if role_capitao_id:
            captain_role_ids.add(role_capitao_id)

        user_role_ids = {r.id for r in interaction.user.roles}
        if captain_role_ids.intersection(user_role_ids):
            return True

        officer_names = {
            "capitão", "capitão da guarda", "capitao", "capitao da guarda",
            "alto-capitão", "alto capitão", "lorde comandante", "lord comandante",
            "comandante da guarda real", "guarda real", "comandante dos cavaleiros negros",
            "comandante", "mestre de armas", "mestre das armas"
        }
        user_role_names = {r.name.lower() for r in interaction.user.roles}
        if officer_names.intersection(user_role_names):
            return True

        return interaction.user.guild_permissions.manage_roles

    async def _extract_applicant_and_char(self, guild: discord.Guild, msg: discord.Message):
        """Identifica de forma robusta o ID do recruta e o nome do personagem do pedido."""
        applicant_id = None
        char_name = "Guarda"

        # 1. Tenta buscar no banco de dados via message_id
        db_app = await db.get_guard_application_by_message(guild.id, msg.id)
        if db_app:
            applicant_id = db_app.get("user_id")
            char_name = db_app.get("char_name") or "Guarda"
            if applicant_id:
                return applicant_id, char_name

        if not msg.embeds:
            return None, char_name

        embed = msg.embeds[0]

        # 2. Busca em campos do embed com menções <@123...>, @Nome ou dígitos
        for field in embed.fields:
            f_name = field.name.lower()
            if any(k in f_name for k in ["voluntário", "voluntario", "candidato", "recruta", "usuário", "usuario", "membro", "soldado", "player", "user"]):
                matches = re.findall(r'\d{17,20}', field.value)
                if matches:
                    applicant_id = int(matches[0])
                    break

                raw_name = field.value.replace("@", "").replace("<", "").replace(">", "").strip().lower()
                for m in guild.members:
                    if m.name.lower() == raw_name or m.display_name.lower() == raw_name or (m.global_name and m.global_name.lower() == raw_name):
                        applicant_id = m.id
                        break
                if applicant_id:
                    break

        # 3. Busca por ID de 17-20 dígitos em qualquer campo, descrição ou footer do embed
        if not applicant_id:
            full_text = f"{embed.title or ''} {embed.description or ''} {embed.footer.text if embed.footer else ''}"
            for field in embed.fields:
                full_text += f" {field.name} {field.value}"
            matches = re.findall(r'\d{17,20}', full_text)
            if matches:
                applicant_id = int(matches[0])

        # 4. Busca pelo Avatar URL caso esteja no thumbnail
        if not applicant_id and embed.thumbnail and embed.thumbnail.url:
            avatar_matches = re.findall(r'/avatars/(\d{17,20})/', embed.thumbnail.url)
            if avatar_matches:
                applicant_id = int(avatar_matches[0])

        # 5. Extração do Nome do Personagem
        for field in embed.fields:
            f_name = field.name.lower()
            if any(k in f_name for k in ["nome de personagem", "personagem", "nome", "char", "ficha"]):
                clean_val = field.value.replace("`", "").strip()
                if clean_val:
                    char_name = clean_val
                    break

        if not char_name or char_name == "Guarda":
            m_obj = guild.get_member(applicant_id) if applicant_id else None
            if m_obj:
                char_name = m_obj.display_name

        return applicant_id, char_name

    @discord.ui.button(label="Aprovar Alistamento", style=discord.ButtonStyle.success, emoji="✅", custom_id="guard_btn:approve")
    async def approve_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer()
            except discord.HTTPException:
                pass

        if not await self._check_captain_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Capitães da Guarda** ou Administradores podem aprovar alistamentos!"),
                ephemeral=True
            )

        msg = interaction.message
        guild = interaction.guild

        applicant_id, char_name = await self._extract_applicant_and_char(guild, msg)
        if not applicant_id:
            return await interaction.followup.send(embed=error_embed("Erro", "Não foi possível identificar o recruta deste pedido."), ephemeral=True)

        applicant = guild.get_member(applicant_id)
        settings = await db.get_guild_settings(guild.id) or {}
        role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
        role_guarda = guild.get_role(role_guarda_id) if role_guarda_id else None

        # 1. Atribui os cargos de Guarda e Recruta da Guarda ao membro
        if applicant:
            roles_to_add = []
            if role_guarda:
                roles_to_add.append(role_guarda)
            role_recruta = discord.utils.get(guild.roles, name="Recruta da Guarda")
            if role_recruta:
                roles_to_add.append(role_recruta)
            if roles_to_add:
                try:
                    await applicant.add_roles(*roles_to_add, reason=f"Alistamento aprovado pelo Capitão {interaction.user.name}")
                except discord.Forbidden:
                    pass

        # 2. Atualiza Nickname do membro (sem prefixos de nomenclatura)
        if applicant:
            new_nick = char_name
            try:
                await applicant.edit(nick=new_nick[:32], reason=f"Aprovado na Guarda por {interaction.user.name}")
            except discord.Forbidden:
                pass

        # 3. Salva no banco de dados
        await db.register_or_update_clan_member(
            user_id=applicant_id,
            guild_id=guild.id,
            char_name=char_name,
            rank_name="Recruta",
            notes=f"Alistamento aprovado por {interaction.user.name}"
        )

        # 4. Atualiza o status do Embed
        embed = msg.embeds[0] if msg.embeds else None
        new_embed = discord.Embed(
            title="🛡️ Alistamento na Guarda: APROVADO! ✅",
            description=f"O pedido de alistamento foi **aprovado** pelo Capitão {interaction.user.mention}!",
            color=COLOR_SUCCESS,
            timestamp=discord.utils.utcnow()
        )
        if embed:
            for field in embed.fields:
                if "Status" not in field.name:
                    new_embed.add_field(name=field.name, value=field.value, inline=field.inline)

        new_embed.add_field(
            name="📌 Status Final",
            value=f"✅ **Aprovado por:** {interaction.user.mention}\n🎖️ **Cargo:** {role_guarda.mention if role_guarda else 'Guarda'}",
            inline=False
        )
        if applicant and applicant.display_avatar:
            new_embed.set_thumbnail(url=applicant.display_avatar.url)

        # Desativa os botões
        for item in self.children:
            item.disabled = True

        await msg.edit(embed=new_embed, view=self)

        # 5. Notifica o candidato por DM
        if applicant:
            try:
                dm_embed = success_embed(
                    "Alistamento Aprovado! ⚔️",
                    f"Saudações, recruta!\nSeu alistamento na **Guarda de Riften** foi **APROVADO** pelo Capitão {interaction.user.mention}!\n\n"
                    f"Pegue seu equipamento no quartel e mantenha a ordem da cidade."
                )
                await applicant.send(embed=dm_embed)
            except discord.HTTPException:
                pass

        await interaction.followup.send(
            embed=success_embed("Recruta Aprovado!", f"O alistamento de <@{applicant_id}> foi confirmado com sucesso."),
            ephemeral=True
        )

    @discord.ui.button(label="Recusar Alistamento", style=discord.ButtonStyle.danger, emoji="❌", custom_id="guard_btn:reject")
    async def reject_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer()
            except discord.HTTPException:
                pass

        if not await self._check_captain_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Capitães da Guarda** ou Administradores podem recusar alistamentos!"),
                ephemeral=True
            )

        msg = interaction.message
        guild = interaction.guild

        applicant_id, char_name = await self._extract_applicant_and_char(guild, msg)
        applicant = guild.get_member(applicant_id) if applicant_id else None

        embed = msg.embeds[0] if msg.embeds else None
        new_embed = discord.Embed(
            title="🛡️ Alistamento na Guarda: RECUSADO ❌",
            description=f"O pedido de alistamento foi **recusado** pelo Capitão {interaction.user.mention}.",
            color=COLOR_ERROR,
            timestamp=discord.utils.utcnow()
        )
        if embed:
            for field in embed.fields:
                if "Status" not in field.name:
                    new_embed.add_field(name=field.name, value=field.value, inline=field.inline)

        new_embed.add_field(
            name="📌 Status Final",
            value=f"❌ **Recusado por:** {interaction.user.mention}",
            inline=False
        )

        for item in self.children:
            item.disabled = True

        await msg.edit(embed=new_embed, view=self)

        if applicant:
            try:
                dm_embed = error_embed(
                    "Alistamento Não Aprovado",
                    f"Saudações.\nSeu pedido de alistamento na **Guarda de Riften** foi avaliado e **recusado** pelo Capitão {interaction.user.mention}.\n"
                    f"Você pode tentar registrar-se como Cidadão ou Comerciante nos portões."
                )
                await applicant.send(embed=dm_embed)
            except discord.HTTPException:
                pass

        await interaction.followup.send(
            embed=warning_embed("Alistamento Recusado", f"O pedido de <@{applicant_id}> foi recusado."),
            ephemeral=True
        )


class ClassRegistrationModal(discord.ui.Modal):
    def __init__(self, class_type: Literal["cidadao", "comerciante", "guarda"]):
        titles = {
            "cidadao": "Registro de Cidadão de Riften",
            "comerciante": "Registro de Comerciante de Riften",
            "guarda": "Alistamento na Guarda de Riften"
        }
        super().__init__(title=titles.get(class_type, "Registro de Membro"))
        self.class_type = class_type

        self.char_name = discord.ui.TextInput(
            label="Nome do Personagem / Apelido",
            placeholder="Digite como você deseja ser chamado(a)...",
            min_length=2,
            max_length=25,
            required=True
        )
        self.add_item(self.char_name)

        self.bio = discord.ui.TextInput(
            label="Motivação / Biografia Breve",
            placeholder="Conte suas habilidades, origem ou por que deseja entrar...",
            style=discord.TextStyle.paragraph,
            max_length=250,
            required=(class_type == "guarda")  # Obrigatório para Guarda, opcional para os outros
        )
        self.add_item(self.bio)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        member = interaction.user

        settings = await db.get_guild_settings(guild.id) or {}

        # ==========================================
        # FLUXO ESPECIAL: GUARDA (REQUER APROVAÇÃO DO CAPITÃO)
        # ==========================================
        if self.class_type == "guarda":
            # 1. Verifica se já possui um pedido pendente
            pending = await db.get_pending_guard_application(guild.id, member.id)
            if pending:
                return await interaction.followup.send(
                    embed=warning_embed(
                        "Solicitação Já Enviada",
                        "Você já possui um pedido de alistamento na Guarda aguardando avaliação dos Capitães!"
                    ),
                    ephemeral=True
                )

            # 2. Identifica o canal do quartel/análise e o cargo de capitão
            guard_channel_id = settings.get("guard_requests_channel_id") or settings.get("log_channel_id")
            guard_channel = guild.get_channel(guard_channel_id) if guard_channel_id else interaction.channel

            role_capitao_id = settings.get("role_capitao_id") or ROLE_ID_CAPITAO
            role_capitao = guild.get_role(role_capitao_id) if role_capitao_id else None

            # 3. Cria o Embed de Solicitação de Alistamento
            app_embed = clan_embed(
                "🛡️ Novo Pedido de Alistamento na Guarda",
                f"Um recruta apresentou-se aos portões solicitando ingresso na **Guarda de Riften**!"
            )
            app_embed.add_field(name="👤 Recruta / Usuário", value=member.mention, inline=True)
            app_embed.add_field(name="🗡️ Nome de Personagem", value=f"`{self.char_name.value}`", inline=True)
            app_embed.add_field(name="📜 Motivação / Ficha", value=self.bio.value if self.bio.value else "*Não informada*", inline=False)
            app_embed.add_field(name="⏳ Status", value="*Aguardando decisão dos Capitães da Guarda*", inline=False)

            if member.display_avatar:
                app_embed.set_thumbnail(url=member.display_avatar.url)

            app_embed.set_footer(text=f"ID do Recruta: {member.id} • Riften Management Bot")

            view = GuardApprovalView()
            mention_str = role_capitao.mention if role_capitao else "⚔️ **Aos Capitães da Guarda:**"

            try:
                msg = await guard_channel.send(content=mention_str, embed=app_embed, view=view)
                await db.create_guard_application(
                    guild_id=guild.id,
                    user_id=member.id,
                    char_name=self.char_name.value,
                    bio=self.bio.value,
                    message_id=msg.id,
                    channel_id=guard_channel.id
                )
            except discord.Forbidden:
                return await interaction.followup.send(
                    embed=error_embed("Erro de Envio", "O bot não possui permissão para enviar a solicitação no canal do quartel."),
                    ephemeral=True
                )

            # Resposta para o usuário
            response_embed = clan_embed(
                "⚔️ Alistamento Enviado com Sucesso!",
                f"Saudações, `{self.char_name.value}`!\n\n"
                f"Sua solicitação de alistamento na **Guarda de Riften** foi entregue aos **Capitães**.\n"
                f"Você receberá uma notificação assim que seu pedido for avaliado pelos superiores.\n\n"
                f"⏳ *Mantenha-se a postos e aguarde o chamado!*"
            )
            return await interaction.followup.send(embed=response_embed, ephemeral=True)

        # ==========================================
        # FLUXO PADRÃO: CIDADÃO OU COMERCIANTE (IMEDIATO)
        # ==========================================
        role_map = {
            "cidadao": ("role_cidadao_id", "🏛️ Cidadão", "Cidadão"),
            "comerciante": ("role_comerciante_id", "💰 Comerciante", "Comerciante")
        }

        setting_key, class_display, rank_name = role_map[self.class_type]
        role_id = settings.get(setting_key) or (ROLE_ID_CIDADAO if self.class_type == "cidadao" else None)
        role = guild.get_role(role_id) if role_id else None

        # 1. Atualizar o apelido no Discord (sem prefixos de classe)
        new_nick = self.char_name.value
        try:
            await member.edit(nick=new_nick[:32], reason=f"Registro de classe: {rank_name}")
        except discord.Forbidden:
            pass

        # 2. Atribuir o Cargo da Classe
        role_assigned = False
        if role:
            try:
                await member.add_roles(role, reason=f"Escolha de classe: {rank_name}")
                role_assigned = True
            except discord.Forbidden:
                pass

        # 3. Salvar no Banco de Dados
        await db.register_or_update_clan_member(
            user_id=member.id,
            guild_id=guild.id,
            char_name=self.char_name.value,
            rank_name=rank_name,
            notes=self.bio.value
        )
        await db.set_player_profession(
            user_id=member.id,
            guild_id=guild.id,
            profession="" if self.class_type == "cidadao" else "Comerciante",
            category="Geral" if self.class_type == "cidadao" else "Artesanato",
            char_name=self.char_name.value
        )
        if self.bio.value:
            await db.set_player_lore(member.id, guild.id, self.bio.value)

        lore_messages = {
            "cidadao": "Você agora é um cidadão oficial de Riften! Aproveite os salões, tavernas e a vida na cidade.",
            "comerciante": "Boas vendas! As bancas do mercado de Riften estão prontas para suas mercadorias e lucros."
        }

        embed = clan_embed(
            f"Registro Concluído: {class_display}",
            f"Bem-vindo(a), {member.mention}!\n\n"
            f"📜 **Nome registrado:** `{self.char_name.value}`\n"
            f"🏷️ **Apelido no servidor:** `{new_nick[:32]}`\n"
            f"🎖️ **Cargo atribuído:** {role.mention if role_assigned else '*Cargo não configurado pelo admin*'}\n\n"
            f"✨ *{lore_messages[self.class_type]}*"
        )
        if member.display_avatar:
            embed.set_thumbnail(url=member.display_avatar.url)

        await interaction.followup.send(embed=embed, ephemeral=True)


class WelcomeClassView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Cidadão", style=discord.ButtonStyle.primary, emoji="🏛️", custom_id="btn_class:cidadao")
    async def btn_cidadao(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(ClassRegistrationModal("cidadao"))
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Comerciante", style=discord.ButtonStyle.success, emoji="💰", custom_id="btn_class:comerciante")
    async def btn_comerciante(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(ClassRegistrationModal("comerciante"))
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Alistar-se como Guarda (Requer Capitão)", style=discord.ButtonStyle.danger, emoji="⚔️", custom_id="btn_class:guarda")
    async def btn_guarda(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(ClassRegistrationModal("guarda"))
            except discord.HTTPException:
                pass


class WelcomeCog(commands.Cog, name="Boas-Vindas & Classes"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        guild = member.guild
        settings = await db.get_guild_settings(guild.id)
        if not settings:
            return

        # 1. Atribuição Automática de Cargo de Entrada (Auto-Role)
        autorole_id = settings.get("autorole_id") or ROLE_ID_CIDADAO
        if autorole_id:
            role = guild.get_role(autorole_id)
            if role:
                try:
                    await member.add_roles(role, reason="Riften Bot - Auto-Role / Cargo Padrão de Cidadão")
                except discord.Forbidden:
                    pass

        # 2. Mensagem de Boas-Vindas no Canal Configurado
        welcome_channel_id = settings.get("welcome_channel_id")
        if welcome_channel_id:
            channel = guild.get_channel(welcome_channel_id)
            if channel and isinstance(channel, discord.TextChannel):
                embed = clan_embed(
                    f"⚔️ Bem-vindo(a) aos portões de {guild.name}!",
                    f"Saudações, {member.mention}! Um novo viajante acaba de cruzar as muralhas de nossa cidade.\n\n"
                    f"👥 **Cidadão nº:** `{guild.member_count}`\n\n"
                    f"🛡️ **Escolha o seu caminho em Riften:**\n"
                    f"• 🏛️ **Cidadão:** Vida civil, tavernas e eventos.\n"
                    f"• 💰 **Comerciante:** Negocie, abra sua loja e movimente o mercado.\n"
                    f"• ⚔️ **Guarda:** Defesa da cidade *(requer avaliação e aprovação dos Capitães)*.\n\n"
                    f"👉 *Clique em um dos botões abaixo para iniciar seu registro!*"
                )
                if member.display_avatar:
                    embed.set_thumbnail(url=member.display_avatar.url)
                if guild.icon:
                    embed.set_footer(text=f"{guild.name} • Sistema de Entrada", icon_url=guild.icon.url)

                try:
                    await channel.send(content=f"👋 {member.mention}", embed=embed, view=WelcomeClassView())
                except discord.Forbidden:
                    pass

        # 3. DM Automática de Boas-Vindas ao novo membro
        try:
            dm_embed = clan_embed(
                f"⚔️ Bem-vindo(a) a {guild.name}!",
                f"Saudações, **{member.display_name}**! Os portões de **Riften** estão abertos para você.\n\n"
                f"Para se registrar, acesse o servidor e use o painel de boas-vindas.\n\n"
                f"**Seus caminhos disponíveis:**\n"
                f"🏛️ **Cidadão** — Vida comunitária, tavernas e eventos do feudo.\n"
                f"💰 **Comerciante** — Abra sua loja, negocie e movimente o mercado.\n"
                f"⚔️ **Guarda** — Defenda as muralhas *(requer aprovação dos Capitães)*.\n\n"
                f"👉 *Use `/painel_boasvindas` no servidor para registrar sua entrada oficial.*\n\n"
                f"*Que sua estadia em Riften seja próspera e honrosa!* 🛡️"
            )
            if guild.icon:
                dm_embed.set_thumbnail(url=guild.icon.url)
            dm_embed.set_footer(text=f"{guild.name} • Sistema de Boas-Vindas Automático")
            await member.send(embed=dm_embed)
        except discord.HTTPException:
            # Usuário pode ter DMs desativadas — ignorar silenciosamente
            pass

    @app_commands.command(name="painel_boasvindas", description="Envia o painel fixo de Boas-Vindas e Registro de Classes (Cidadão/Comerciante/Guarda).")
    @app_commands.describe(
        titulo="Título do painel de boas-vindas",
        descricao="Texto de apresentação da cidade e classes"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_boasvindas(
        self,
        interaction: discord.Interaction,
        titulo: str = "Portões de Riften - Registro de Entrada",
        descricao: str = (
            "Seja bem-vindo(a) a **Riften**!\n\n"
            "Antes de explorar a cidade, declare sua ocupação nos portões:\n\n"
            "🏛️ **Cidadão** — Acesso imediato à vida comunitária, tavernas e eventos.\n"
            "💰 **Comerciante** — Acesso imediato às feiras, lojas e bancas de comércio.\n"
            "⚔️ **Guarda** — Defensor juramentado *(requer aprovação da Capitania da Guarda)*.\n\n"
            "👇 **Clique no botão correspondente à sua classe para se registrar:**"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"🏰 {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/2592/2592317.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Registro Oficial", icon_url=interaction.guild.icon.url)

        await interaction.channel.send(embed=embed, view=WelcomeClassView())
        await interaction.followup.send(embed=success_embed("Painel Publicado!", "O painel de classes foi enviado com sucesso no canal."), ephemeral=True)

    @app_commands.command(name="registrar", description="Registra manualmente um membro definindo seu nome e classe.")
    @app_commands.describe(
        membro="Membro que será registrado",
        nome_ou_nick="Nome ou Nick de RPG do membro",
        classe="Classe do membro (Cidadão, Comerciante ou Guarda)"
    )
    async def registrar(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nome_ou_nick: str,
        classe: Literal["Cidadão", "Comerciante", "Guarda"]
    ):
        await interaction.response.defer(ephemeral=False)
        guild = interaction.guild

        # 1. Validação de Permissão (Admin, Gerenciar Cargos ou Oficiais/Capitães)
        is_admin = interaction.user.guild_permissions.administrator
        has_manage_roles = interaction.user.guild_permissions.manage_roles

        user_role_ids = {r.id for r in interaction.user.roles}
        officer_role_ids = {
            ROLE_ID_LORDE_COMANDANTE, ROLE_ID_GUARDA_REAL, ROLE_ID_COMANDANTE,
            ROLE_ID_CAPITAO_REAL, ROLE_ID_CAPITAO, ROLE_ID_MESTRE_DE_ARMAS
        }
        settings = await db.get_guild_settings(guild.id) or {}
        role_capitao_id = settings.get("role_capitao_id")
        if role_capitao_id:
            officer_role_ids.add(role_capitao_id)

        is_officer = bool(officer_role_ids.intersection(user_role_ids))

        if not (is_admin or has_manage_roles or is_officer):
            return await interaction.followup.send(
                embed=error_embed(
                    "Acesso Negado ⛔",
                    "Você precisa ser **Administrador**, ter a permissão de **Gerenciar Cargos** ou ser um **Capitão/Oficial** para registrar membros!"
                ),
                ephemeral=True
            )

        role_keys = {
            "Cidadão": "role_cidadao_id",
            "Comerciante": "role_comerciante_id",
            "Guarda": "role_guarda_id"
        }
        role_id = settings.get(role_keys[classe]) or (ROLE_ID_CIDADAO if classe == "Cidadão" else (ROLE_ID_GUARDA if classe == "Guarda" else None))
        role = guild.get_role(role_id) if role_id else None

        new_nick = nome_ou_nick
        try:
            await membro.edit(nick=new_nick[:32], reason=f"Registro manual feito por {interaction.user.name}")
        except discord.Forbidden:
            pass

        role_added = False
        if role:
            try:
                await membro.add_roles(role, reason=f"Registro manual por {interaction.user.name}")
                role_added = True
            except discord.Forbidden:
                pass

        await db.register_or_update_clan_member(
            user_id=membro.id,
            guild_id=guild.id,
            char_name=nome_ou_nick,
            rank_name=classe
        )

        embed = success_embed(
            "Membro Registrado com Sucesso!",
            f"👤 **Membro:** {membro.mention}\n"
            f"🏷️ **Novo Nick:** `{new_nick[:32]}`\n"
            f"🎖️ **Classe / Patente:** `{classe}`\n"
            f"🛡️ **Cargo Atribuído:** {role.mention if role_added else '*Cargo não configurado*'}\n"
            f"👑 **Registrado por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(WelcomeCog(bot))
