"""Sistema de entrada do Windhelm: boas-vindas com botões (Cidadão / Comerciante / Guarda)
e alistamento da Guarda com aprovação dos Capitães."""

import asyncio
import json
import random
from pathlib import Path
from typing import Literal

import discord
from discord import app_commands
from discord.ext import commands

SETTINGS_FILE = Path(__file__).parent / "entrada_config.json"
APPS_FILE = Path(__file__).parent / "alistamentos.json"

COLOR_CLAN = 0x9B59B6
COLOR_OK = 0x57F287
COLOR_ERR = 0xED4245

# Canais
WELCOME_CHANNEL_ID = 1530693422430556263   # Canal de boas-vindas
RECRUITS_CHANNEL_ID = 1558271315595624550  # Lista de recrutas
DECREES_CHANNEL_ID = 1558271213426573334   # Decretos e Leis
TRAVELER_ROLE_ID = 1530964214347468930      # Cargo automático ao entrar (Viajante)

# Zoeira: o alvo apanhou de martelo do Sven 🔨
ZOEIRA_USER_ID = 435797071996518400
ZOEIRA_CHANNEL_IDS = {1558270909746380892, 1554131518685847624}
ZOEIRA_FRASES = [
    "🤫 Silêncio! Você só poderá falar quando ganhar do Sven!",
    "🔨 Shhh... quem apanhou de martelo não tem direito a opinião!",
    "🤐 Silêncio! Volte quando vencer o Sven num duelo!",
    "🔨 O Sven mandou avisar: primeiro aguente o martelo, depois fale!",
    "🛡️ Voz negada! Só falará após derrotar o Sven!",
    "😴 Ainda dolorido do martelo? Fique quietinho até vencer o Sven!",
    "📜 Decreto real: o martelado está proibido de falar até derrotar o Sven!",
    "🔨 *TOC!* Mais uma martelada pra lembrar: silêncio até ganhar do Sven!",
]

# Cargos padrão (podem ser sobrescritos com /config_entrada)
DEFAULT_ROLES = {
    "cidadao": 1558863782409670726,
    "guarda": 1530723203675193445,
    "capitao": 1530724747808215252,
    "comerciante": None,
}
OFFICER_ROLE_IDS = {
    1530723033512415362,  # Lorde Comandante
    1530722847989698770,  # Comandante
    1530723317072396478,  # Guarda Real
    1543079014162239499,  # Capitão Real
    1530724747808215252,  # Capitão
    1543077204530036757,  # Mestre de Armas
}


def _load(path: Path) -> dict:
    if path.exists():
        return json.loads(path.read_text(encoding="utf-8"))
    return {}


def _save(path: Path, data: dict) -> None:
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")


def get_role_id(guild_id: int, key: str):
    cfg = _load(SETTINGS_FILE).get(str(guild_id), {})
    return cfg.get(f"role_{key}") or DEFAULT_ROLES.get(key)


def build_welcome_embed(guild: discord.Guild, member: discord.Member | None = None) -> discord.Embed:
    who = f"Saudações, {member.mention}! Um novo viajante acaba de cruzar as muralhas de nossa cidade.\n\n" if member \
        else "Seja bem-vindo(a) a **Windhelm**!\n\n"
    count = f"👥 **Cidadão nº:** `{guild.member_count}`\n\n" if member else ""
    embed = discord.Embed(
        title="⚔️ Bem-vindo(a) aos portões de Windhelm!",
        description=(
            f"{who}{count}"
            "🛡️ **Escolha o seu caminho em Windhelm:**\n"
            "• 🏛️ **Cidadão:** Vida civil, tavernas e eventos.\n"
            "• 💰 **Comerciante:** Negocie, abra sua loja e movimente o mercado.\n"
            "• ⚔️ **Guarda:** Defesa da cidade *(requer avaliação e aprovação dos Capitães)*.\n\n"
            "👉 *Clique em um dos botões abaixo para iniciar seu registro!*"
        ),
        color=COLOR_CLAN,
        timestamp=discord.utils.utcnow(),
    )
    if member:
        embed.set_thumbnail(url=member.display_avatar.url)
    footer_icon = guild.icon.url if guild.icon else None
    embed.set_footer(text="Windhelm • Sistema de Entrada", icon_url=footer_icon)
    return embed


# ==========================================
# Alistamento da Guarda
# ==========================================
class GuardApprovalView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @staticmethod
    def _is_officer(member: discord.Member) -> bool:
        if member.guild_permissions.administrator:
            return True
        ids = {r.id for r in member.roles}
        cap = get_role_id(member.guild.id, "capitao")
        return bool(ids & OFFICER_ROLE_IDS) or (cap in ids)

    async def _finish(self, interaction: discord.Interaction, approved: bool):
        if not self._is_officer(interaction.user):
            return await interaction.response.send_message(
                "⛔ Apenas **Capitães da Guarda** ou administradores podem decidir alistamentos.", ephemeral=True
            )
        await interaction.response.defer()

        apps = _load(APPS_FILE)
        app = apps.get(str(interaction.message.id))
        if not app:
            return await interaction.followup.send("❌ Pedido não encontrado nos registros.", ephemeral=True)

        guild = interaction.guild
        applicant = guild.get_member(app["user_id"])
        char_name = app["char_name"]

        if approved and applicant:
            roles = []
            guarda = guild.get_role(get_role_id(guild.id, "guarda") or 0)
            if guarda:
                roles.append(guarda)
            recruta = discord.utils.get(guild.roles, name="Recruta da Guarda")
            if recruta:
                roles.append(recruta)
            try:
                if roles:
                    await applicant.add_roles(*roles, reason=f"Alistamento aprovado por {interaction.user}")
                await applicant.edit(nick=char_name[:32], reason="Aprovado na Guarda")
            except discord.Forbidden:
                pass

        old = interaction.message.embeds[0]
        embed = discord.Embed(
            title="🛡️ Alistamento na Guarda: " + ("APROVADO ✅" if approved else "RECUSADO ❌"),
            description=f"Pedido {'aprovado' if approved else 'recusado'} por {interaction.user.mention}.",
            color=COLOR_OK if approved else COLOR_ERR,
            timestamp=discord.utils.utcnow(),
        )
        for f in old.fields:
            if "Status" not in f.name:
                embed.add_field(name=f.name, value=f.value, inline=f.inline)
        if old.thumbnail:
            embed.set_thumbnail(url=old.thumbnail.url)
        for item in self.children:
            item.disabled = True
        await interaction.message.edit(content=None, embed=embed, view=self)

        apps.pop(str(interaction.message.id), None)
        _save(APPS_FILE, apps)

        if applicant:
            try:
                await applicant.send(
                    f"⚔️ Seu alistamento na **Guarda de Windhelm** foi **{'APROVADO' if approved else 'recusado'}** "
                    f"pelo Capitão {interaction.user.display_name}."
                )
            except discord.HTTPException:
                pass

    @discord.ui.button(label="Aprovar Alistamento", style=discord.ButtonStyle.success, emoji="✅", custom_id="guard_btn:approve")
    async def approve(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._finish(interaction, True)

    @discord.ui.button(label="Recusar Alistamento", style=discord.ButtonStyle.danger, emoji="❌", custom_id="guard_btn:reject")
    async def reject(self, interaction: discord.Interaction, button: discord.ui.Button):
        await self._finish(interaction, False)


class ClassRegistrationModal(discord.ui.Modal):
    def __init__(self, class_type: Literal["cidadao", "comerciante", "guarda"]):
        titles = {
            "cidadao": "Registro de Cidadão de Windhelm",
            "comerciante": "Registro de Comerciante de Windhelm",
            "guarda": "Alistamento na Guarda de Windhelm",
        }
        super().__init__(title=titles[class_type])
        self.class_type = class_type
        self.char_name = discord.ui.TextInput(
            label="Nome do Personagem / Apelido",
            placeholder="Digite como você deseja ser chamado(a)...",
            min_length=2, max_length=25,
        )
        self.bio = discord.ui.TextInput(
            label="Motivação / Biografia Breve",
            placeholder="Conte suas habilidades, origem ou por que deseja entrar...",
            style=discord.TextStyle.paragraph, max_length=250,
            required=(class_type == "guarda"),
        )
        self.add_item(self.char_name)
        self.add_item(self.bio)

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        guild, member = interaction.guild, interaction.user
        name = self.char_name.value

        if self.class_type == "guarda":
            apps = _load(APPS_FILE)
            if any(a["user_id"] == member.id and a["guild_id"] == guild.id for a in apps.values()):
                return await interaction.followup.send(
                    "⏳ Você já possui um pedido de alistamento aguardando avaliação!", ephemeral=True
                )

            channel = guild.get_channel(RECRUITS_CHANNEL_ID)
            if not channel:
                return await interaction.followup.send("❌ Canal da lista de recrutas não encontrado.", ephemeral=True)

            embed = discord.Embed(
                title="🛡️ Novo Pedido de Alistamento na Guarda",
                description="Um recruta apresentou-se aos portões solicitando ingresso na **Guarda de Windhelm**!",
                color=COLOR_CLAN, timestamp=discord.utils.utcnow(),
            )
            embed.add_field(name="👤 Recruta / Usuário", value=member.mention, inline=True)
            embed.add_field(name="🗡️ Nome de Personagem", value=f"`{name}`", inline=True)
            embed.add_field(name="📜 Motivação / Ficha", value=self.bio.value or "*Não informada*", inline=False)
            embed.add_field(name="⏳ Status", value="*Aguardando decisão dos Capitães da Guarda*", inline=False)
            embed.set_thumbnail(url=member.display_avatar.url)
            embed.set_footer(text=f"ID do Recruta: {member.id} • Windhelm")

            cap_id = get_role_id(guild.id, "capitao")
            mention = f"<@&{cap_id}>" if cap_id else "⚔️ **Aos Capitães da Guarda:**"
            try:
                msg = await channel.send(content=mention, embed=embed, view=GuardApprovalView())
            except discord.Forbidden:
                return await interaction.followup.send("❌ Sem permissão para enviar na lista de recrutas.", ephemeral=True)

            apps[str(msg.id)] = {"user_id": member.id, "guild_id": guild.id, "char_name": name, "bio": self.bio.value}
            _save(APPS_FILE, apps)
            return await interaction.followup.send(
                f"⚔️ Saudações, `{name}`! Seu pedido foi entregue aos **Capitães**. Você será avisado da decisão.",
                ephemeral=True,
            )

        labels = {"cidadao": "Cidadão", "comerciante": "Comerciante"}
        role_id = get_role_id(guild.id, self.class_type)
        role = guild.get_role(role_id) if role_id else None
        assigned = False
        try:
            await member.edit(nick=name[:32], reason=f"Registro: {labels[self.class_type]}")
        except discord.Forbidden:
            pass
        if role:
            try:
                await member.add_roles(role, reason=f"Registro: {labels[self.class_type]}")
                assigned = True
            except discord.Forbidden:
                pass
        await interaction.followup.send(
            f"✅ **Registro concluído: {labels[self.class_type]}**\n"
            f"📜 Nome: `{name}`\n"
            f"🎖️ Cargo: {role.mention if assigned else '*não configurado/sem permissão*'}",
            ephemeral=True,
        )


class WelcomeClassView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Cidadão", style=discord.ButtonStyle.primary, emoji="🏛️", custom_id="btn_class:cidadao")
    async def cidadao(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClassRegistrationModal("cidadao"))

    @discord.ui.button(label="Comerciante", style=discord.ButtonStyle.success, emoji="💰", custom_id="btn_class:comerciante")
    async def comerciante(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClassRegistrationModal("comerciante"))

    @discord.ui.button(label="Alistar-se como Guarda (Requer Capitão)", style=discord.ButtonStyle.danger, emoji="⚔️", custom_id="btn_class:guarda")
    async def guarda(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ClassRegistrationModal("guarda"))


class Entrada(commands.Cog):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def cog_load(self):
        self.bot.add_view(WelcomeClassView())
        self.bot.add_view(GuardApprovalView())

    @commands.Cog.listener()
    async def on_member_join(self, member: discord.Member):
        if member.bot:
            return

        # Cargo automático: Viajante
        role = member.guild.get_role(TRAVELER_ROLE_ID)
        if role:
            try:
                await member.add_roles(role, reason="Entrada no servidor: Viajante")
            except discord.HTTPException:
                pass

        # Mensagem de boas-vindas no PV
        dm = discord.Embed(
            title=f"⚔️ Bem-vindo(a) a {member.guild.name}, viajante!",
            description=(
                f"Saudações, {member.mention}! Você recebeu o cargo **Viajante**.\n\n"
                "📜 **Próximos passos:**\n"
                f"1️⃣ Vá ao canal <#{WELCOME_CHANNEL_ID}> e escolha seu caminho: "
                "**Cidadão**, **Comerciante** ou **Guarda**.\n"
                "2️⃣ Preencha o formulário com o nome do seu personagem.\n"
                "3️⃣ Para a **Guarda**, aguarde a avaliação dos Capitães — você será avisado aqui.\n"
                f"4️⃣ Acompanhe os <#{DECREES_CHANNEL_ID}> para ficar por dentro das leis da cidade."
            ),
            color=COLOR_CLAN,
        )
        try:
            await member.send(embed=dm)
        except discord.HTTPException:
            pass  # PV fechado

        channel = member.guild.get_channel(WELCOME_CHANNEL_ID)
        if not channel:
            return
        try:
            await channel.send(
                content=f"👋 {member.mention}",
                embed=build_welcome_embed(member.guild, member),
                view=WelcomeClassView(),
            )
        except discord.Forbidden:
            pass

    @commands.Cog.listener()
    async def on_message(self, message: discord.Message):
        """Copia mensagens do canal Decretos e Leis no PV de todos os Cidadãos."""
        if message.channel.id != DECREES_CHANNEL_ID or not message.guild:
            return
        if message.author.id == self.bot.user.id:
            return

        role_id = get_role_id(message.guild.id, "cidadao")
        role = message.guild.get_role(role_id) if role_id else None
        if not role:
            return

        embed = discord.Embed(
            title="📜 Decretos e Leis",
            description=message.content or None,
            color=COLOR_CLAN,
            timestamp=message.created_at,
        )
        embed.set_author(name=message.author.display_name, icon_url=message.author.display_avatar.url)
        files_links = [a.url for a in message.attachments]
        if files_links:
            embed.add_field(name="📎 Anexos", value="\n".join(files_links), inline=False)
            if message.attachments[0].content_type and message.attachments[0].content_type.startswith("image/"):
                embed.set_image(url=message.attachments[0].url)
        embed.add_field(name="🔗 Mensagem original", value=f"[Abrir]({message.jump_url})", inline=False)
        embed.set_footer(text=message.guild.name)

        for member in role.members:
            if member.bot:
                continue
            try:
                await member.send(embed=embed)
            except discord.HTTPException:
                pass
            await asyncio.sleep(1)  # evita rate limit

    @commands.Cog.listener("on_message")
    async def zoeira_sven(self, message: discord.Message):
        """Zoeira: responde ao alvo com frases aleatórias nos canais definidos."""
        if message.author.id != ZOEIRA_USER_ID or message.channel.id not in ZOEIRA_CHANNEL_IDS:
            return
        if not _load(SETTINGS_FILE).get("meme_ativo", True):
            return
        try:
            await message.reply(random.choice(ZOEIRA_FRASES), mention_author=True)
        except discord.HTTPException:
            pass

    @app_commands.command(name="desativa_meme", description="Liga/desliga a zoeira do Sven (alterna a cada uso).")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.guild_only()
    async def desativa_meme(self, interaction: discord.Interaction):
        data = _load(SETTINGS_FILE)
        novo = not data.get("meme_ativo", True)
        data["meme_ativo"] = novo
        _save(SETTINGS_FILE, data)
        await interaction.response.send_message(
            "🔨 Zoeira **LIGADA**." if novo else "🤫 Zoeira **DESLIGADA**.", ephemeral=True
        )

    @app_commands.command(name="painel_boasvindas", description="Publica o painel de registro (Cidadão/Comerciante/Guarda) neste canal.")
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.guild_only()
    async def painel_boasvindas(self, interaction: discord.Interaction):
        await interaction.channel.send(embed=build_welcome_embed(interaction.guild), view=WelcomeClassView())
        await interaction.response.send_message("✅ Painel publicado.", ephemeral=True)

    @app_commands.command(name="config_entrada", description="Define os cargos usados no registro de entrada.")
    @app_commands.describe(
        cidadao="Cargo de Cidadão", comerciante="Cargo de Comerciante",
        guarda="Cargo de Guarda", capitao="Cargo de Capitão (aprova alistamentos)",
    )
    @app_commands.checks.has_permissions(administrator=True)
    @app_commands.guild_only()
    async def config_entrada(
        self,
        interaction: discord.Interaction,
        cidadao: discord.Role | None = None,
        comerciante: discord.Role | None = None,
        guarda: discord.Role | None = None,
        capitao: discord.Role | None = None,
    ):
        data = _load(SETTINGS_FILE)
        cfg = data.setdefault(str(interaction.guild_id), {})
        for key, role in (("cidadao", cidadao), ("comerciante", comerciante), ("guarda", guarda), ("capitao", capitao)):
            if role:
                cfg[f"role_{key}"] = role.id
        _save(SETTINGS_FILE, data)

        lines = []
        for key in ("cidadao", "comerciante", "guarda", "capitao"):
            rid = get_role_id(interaction.guild_id, key)
            lines.append(f"• {key.capitalize()}: {f'<@&{rid}>' if rid else 'não definido'}")
        await interaction.response.send_message("✅ Cargos de entrada:\n" + "\n".join(lines), ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(Entrada(bot))
