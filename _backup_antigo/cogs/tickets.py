"""
Sistema completo e interativo de Tickets e Atendimento Privado para o Bot Riften.
Melhorias v2:
  - Categorias de ticket (Geral, Comércio, Denúncia, Sugestão)
  - Transcrição automática ao fechar (enviada ao canal de logs)
  - DM ao usuário quando ticket for fechado
"""

import discord
from discord import app_commands
from discord.ext import commands
import asyncio
import io
from datetime import datetime, timezone
from typing import Optional
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, warning_embed, clan_embed
from config import COLOR_DEFAULT, COLOR_WARNING


# ==============================================================================
# TIPOS DE TICKET
# ==============================================================================
TICKET_TYPES = {
    "geral":     {"label": "Suporte Geral",  "emoji": "📋", "color": 0x5865F2, "desc": "Dúvidas gerais e suporte ao usuário"},
    "comercio":  {"label": "Comércio",       "emoji": "🛒", "color": 0xF5A623, "desc": "Transações, lojas, contratações e comércio"},
    "denuncia":  {"label": "Denúncia",       "emoji": "⚠️",  "color": 0xED4245, "desc": "Reportar infrações, comportamento, violações"},
    "sugestao":  {"label": "Sugestão",       "emoji": "💡", "color": 0x57F287, "desc": "Ideias e melhorias para o servidor"},
}


# ==============================================================================
# HELPER: GERAR TRANSCRIÇÃO DO TICKET
# ==============================================================================
async def generate_ticket_transcript(channel: discord.TextChannel) -> io.BytesIO:
    """Coleta todas as mensagens do canal e gera um arquivo .txt de transcrição."""
    lines = [
        f"=== TRANSCRIÇÃO DO TICKET: #{channel.name} ===",
        f"Canal: {channel.name} (ID: {channel.id})",
        f"Gerado em: {datetime.now(timezone.utc).strftime('%d/%m/%Y %H:%M:%S UTC')}",
        "=" * 60,
        "",
    ]

    try:
        async for msg in channel.history(limit=500, oldest_first=True):
            if msg.author.bot and not msg.embeds:
                continue
            timestamp = msg.created_at.strftime("%d/%m/%Y %H:%M")
            author = f"{msg.author.display_name} ({msg.author.name})"

            if msg.embeds:
                for embed in msg.embeds:
                    title = embed.title or "[Embed sem título]"
                    desc = embed.description or ""
                    lines.append(f"[{timestamp}] {author} [EMBED]: {title}")
                    if desc:
                        lines.append(f"  {desc[:300]}")
            elif msg.content:
                lines.append(f"[{timestamp}] {author}: {msg.content}")

            for att in msg.attachments:
                lines.append(f"  [Anexo]: {att.url}")
    except Exception as e:
        lines.append(f"[ERRO ao coletar mensagens: {e}]")

    content = "\n".join(lines)
    return io.BytesIO(content.encode("utf-8"))


# ==============================================================================
# VIEW: CONTROLE DO TICKET (Fechar / Assumir)
# ==============================================================================
class TicketControlView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Fechar Ticket", style=discord.ButtonStyle.danger, emoji="🔒", custom_id="ticket_btn:close")
    async def close_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer()
        channel = interaction.channel
        guild = interaction.guild

        ticket = await db.get_ticket_by_channel(channel.id)
        if not ticket:
            return await interaction.followup.send(embed=error_embed("Erro", "Este canal não é um ticket registrado."), ephemeral=True)

        if ticket.get("status") == "closed":
            return await interaction.followup.send(embed=warning_embed("Ticket já Fechado", "Este ticket já se encontra encerrado."), ephemeral=True)

        # 1. Gera transcrição ANTES de fechar
        transcript_buf = await generate_ticket_transcript(channel)
        ticket_id = ticket.get("ticket_id", "?")
        transcript_file = discord.File(
            transcript_buf,
            filename=f"ticket-{ticket_id}-{channel.name}.txt"
        )

        # 2. Envia transcrição para o canal de logs de tickets
        settings = await db.get_guild_settings(guild.id) or {}
        log_channel_id = settings.get("ticket_log_channel_id") or settings.get("log_channel_id")
        log_channel = guild.get_channel(log_channel_id) if log_channel_id else None

        creator = guild.get_member(ticket["user_id"])
        claimed_by = guild.get_member(ticket.get("claimed_by") or 0)

        creator_mention = creator.mention if creator else f"<@{ticket.get('user_id', 0)}>"

        if log_channel:
            log_embed = clan_embed(
                f"📋 Transcrição — Ticket #{ticket_id}",
                f"**Canal:** `#{channel.name}`\n"
                f"**Criado por:** {creator_mention}\n"
                f"**Atendente:** {claimed_by.mention if claimed_by else '*Não assumido*'}\n"
                f"**Fechado por:** {interaction.user.mention}\n"
                f"**Data de Fechamento:** <t:{int(datetime.now(timezone.utc).timestamp())}:F>"
            )
            try:
                # Recria o buffer para a segunda leitura
                transcript_buf2 = await generate_ticket_transcript(channel)
                transcript_file2 = discord.File(
                    transcript_buf2,
                    filename=f"ticket-{ticket_id}-{channel.name}.txt"
                )
                await log_channel.send(embed=log_embed, file=transcript_file2)
            except Exception:
                pass

        # 3. Atualiza status no banco de dados
        await db.close_ticket(channel.id)

        # 4. Remove permissão do criador de enviar mensagens
        if creator:
            await channel.set_permissions(creator, send_messages=False, read_messages=True)

        # 5. DM ao usuário avisando que o ticket foi fechado
        if creator:
            try:
                dm_embed = base_embed(
                    "🔒 Seu Ticket foi Fechado",
                    f"O seu ticket **#{ticket_id}** (`#{channel.name}`) foi encerrado por {interaction.user.mention}.\n\n"
                    f"A transcrição completa do atendimento foi arquivada pela equipe.\n"
                    f"Se precisar de mais ajuda, abra um novo ticket no servidor! 😊"
                )
                await creator.send(embed=dm_embed)
            except discord.HTTPException:
                pass

        # 6. Mensagem de fechamento no canal
        embed = warning_embed(
            "Ticket Fechado",
            f"Este ticket foi fechado por {interaction.user.mention}.\n"
            f"Clique no botão abaixo para **deletar permanentemente** este canal."
        )

        view = discord.ui.View(timeout=None)
        delete_btn = discord.ui.Button(label="Deletar Canal", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="ticket_btn:delete")

        async def delete_callback(btn_interaction: discord.Interaction):
            await btn_interaction.response.send_message("🗑️ Deletando este canal em 5 segundos...")
            await asyncio.sleep(5)
            await channel.delete(reason="Ticket finalizado e deletado.")

        delete_btn.callback = delete_callback
        view.add_item(delete_btn)

        await channel.send(embed=embed, view=view)

    @discord.ui.button(label="Assumir Atendimento", style=discord.ButtonStyle.primary, emoji="🙋", custom_id="ticket_btn:claim")
    async def claim_ticket_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        channel = interaction.channel
        ticket = await db.get_ticket_by_channel(channel.id)

        if not ticket:
            return await interaction.response.send_message(embed=error_embed("Erro", "Este canal não é um ticket registrado."), ephemeral=True)

        if ticket.get("claimed_by"):
            staff = interaction.guild.get_member(ticket["claimed_by"])
            staff_mention = staff.mention if staff else f"<@{ticket['claimed_by']}>"
            return await interaction.response.send_message(
                embed=warning_embed("Ticket Já Assumido", f"Este ticket já foi assumido por {staff_mention}."),
                ephemeral=True
            )

        await db.claim_ticket(channel.id, interaction.user.id)
        embed = success_embed(
            "Atendimento Assumido",
            f"O atendente {interaction.user.mention} assumiu a responsabilidade por este ticket!"
        )
        await interaction.response.send_message(embed=embed)


# ==============================================================================
# VIEW: PAINEL DE ABERTURA COM CATEGORIAS
# ==============================================================================
async def _open_ticket_for_type(interaction: discord.Interaction, ticket_type: str):
    """Abre um ticket com o tipo especificado."""
    await interaction.response.defer(ephemeral=True)
    guild = interaction.guild
    user = interaction.user
    type_info = TICKET_TYPES.get(ticket_type, TICKET_TYPES["geral"])

    # Verifica se o usuário já possui ticket aberto
    existing_ticket = await db.get_user_open_ticket(guild.id, user.id)
    if existing_ticket:
        chan = guild.get_channel(existing_ticket["channel_id"])
        if chan:
            return await interaction.followup.send(
                embed=warning_embed("Ticket Existente", f"Você já possui um ticket aberto em {chan.mention}."),
                ephemeral=True
            )

    settings = await db.get_guild_settings(guild.id) or {}
    category_id = settings.get("ticket_category_id")
    category = guild.get_channel(category_id) if category_id else None
    support_role_id = settings.get("ticket_support_role_id")
    support_role = guild.get_role(support_role_id) if support_role_id else None

    overwrites = {
        guild.default_role: discord.PermissionOverwrite(read_messages=False),
        user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
        guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True, manage_permissions=True)
    }
    if support_role:
        overwrites[support_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True)

    # Nome do canal inclui o tipo de ticket
    type_slug = {"geral": "geral", "comercio": "comercio", "denuncia": "denuncia", "sugestao": "sugestao"}.get(ticket_type, "ticket")
    channel_name = f"{type_slug}-{user.name[:12]}"

    try:
        ticket_channel = await guild.create_text_channel(
            name=channel_name,
            category=category if isinstance(category, discord.CategoryChannel) else None,
            overwrites=overwrites,
            topic=f"{type_info['emoji']} {type_info['label']} | Aberto por {user.display_name}",
            reason=f"Ticket [{type_info['label']}] aberto por {user.name}"
        )
    except discord.Forbidden:
        return await interaction.followup.send(
            embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para criar canais de texto."),
            ephemeral=True
        )

    ticket_id = await db.create_ticket(guild.id, user.id, ticket_channel.id)

    welcome_embed = discord.Embed(
        title=f"{type_info['emoji']} Ticket #{ticket_id} — {type_info['label']}",
        description=(
            f"Olá {user.mention}, seu atendimento foi iniciado!\n\n"
            f"📌 **Categoria:** {type_info['emoji']} **{type_info['label']}**\n"
            f"📝 *{type_info['desc']}*\n\n"
            f"Descreva detalhadamente o que você precisa.\n"
            f"Nossa equipe responderá o mais breve possível.\n\n"
            f"Use os botões abaixo para gerenciar o ticket:"
        ),
        color=type_info["color"],
        timestamp=datetime.now(timezone.utc)
    )
    welcome_embed.set_footer(text="Riften Management Bot • Sistema de Tickets")

    mention_str = f"{user.mention} " + (support_role.mention if support_role else "")
    await ticket_channel.send(content=mention_str, embed=welcome_embed, view=TicketControlView())
    await interaction.followup.send(
        embed=success_embed("Ticket Criado!", f"Seu atendimento **{type_info['label']}** foi iniciado em {ticket_channel.mention}."),
        ephemeral=True
    )


class TicketLaunchView(discord.ui.View):
    """Painel principal de abertura de tickets com 4 categorias."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Suporte Geral", style=discord.ButtonStyle.secondary, emoji="📋", custom_id="ticket_btn:open_geral")
    async def open_geral(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _open_ticket_for_type(interaction, "geral")

    @discord.ui.button(label="Comércio", style=discord.ButtonStyle.primary, emoji="🛒", custom_id="ticket_btn:open_comercio")
    async def open_comercio(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _open_ticket_for_type(interaction, "comercio")

    @discord.ui.button(label="Denúncia", style=discord.ButtonStyle.danger, emoji="⚠️", custom_id="ticket_btn:open_denuncia")
    async def open_denuncia(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _open_ticket_for_type(interaction, "denuncia")

    @discord.ui.button(label="Sugestão", style=discord.ButtonStyle.success, emoji="💡", custom_id="ticket_btn:open_sugestao")
    async def open_sugestao(self, interaction: discord.Interaction, button: discord.ui.Button):
        await _open_ticket_for_type(interaction, "sugestao")


# ==============================================================================
# COG: TICKETS
# ==============================================================================
class TicketsCog(commands.Cog, name="Sistema de Tickets"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="painel_ticket", description="Envia o painel interativo de suporte para abertura de tickets.")
    @app_commands.describe(
        titulo="Título do painel de suporte",
        descricao="Texto de instruções aos membros"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_ticket(
        self,
        interaction: discord.Interaction,
        titulo: str = "Central de Atendimento & Suporte",
        descricao: str = (
            "Precisa de ajuda, quer reportar algo ou tem uma sugestão?\n"
            "Selecione a categoria do seu atendimento abaixo e clique no botão correspondente!\n\n"
            "📋 **Suporte Geral** — Dúvidas e ajuda geral\n"
            "🛒 **Comércio** — Lojas, transações e empregos\n"
            "⚠️ **Denúncia** — Reportar infrações ou comportamentos\n"
            "💡 **Sugestão** — Ideias para melhorar o servidor"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = base_embed(
            f"📩 {titulo}",
            f"{descricao}\n\n*Clique no botão da categoria desejada para iniciar seu atendimento individual.*"
        )
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3256/3256012.png")

        await interaction.channel.send(embed=embed, view=TicketLaunchView())
        await interaction.followup.send(
            embed=success_embed("Painel Enviado", "O painel de tickets com categorias foi publicado neste canal com sucesso!"),
            ephemeral=True
        )


async def setup(bot: commands.Bot):
    cog = TicketsCog(bot)
    await bot.add_cog(cog)
