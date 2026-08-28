"""
Sistema completo e interativo de Tickets e Atendimento Privado para o Bot Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
import asyncio
from typing import Optional
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, warning_embed
from config import COLOR_DEFAULT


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

        # Atualiza status no banco de dados
        await db.close_ticket(channel.id)

        # Remove permissão do criador de enviar mensagens
        creator = guild.get_member(ticket["user_id"])
        if creator:
            await channel.set_permissions(creator, send_messages=False, read_messages=True)

        embed = warning_embed(
            "Ticket Fechado",
            f"Este ticket foi fechado por {interaction.user.mention}.\n"
            f"Clique no botão abaixo para **deletar permanentemente** este canal em 5 segundos."
        )

        view = discord.ui.View(timeout=None)
        delete_btn = discord.ui.Button(label="Deletar Canal", style=discord.ButtonStyle.danger, emoji="🗑️", custom_id="ticket_btn:delete")

        async def delete_callback(btn_interaction: discord.Interaction):
            await btn_interaction.response.send_message("🗑️ Deletando este canal de ticket em 5 segundos...")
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


class TicketLaunchView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Abrir Ticket", style=discord.ButtonStyle.success, emoji="📩", custom_id="ticket_btn:open")
    async def open_ticket(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        guild = interaction.guild
        user = interaction.user

        # 1. Verifica se o usuário já possui ticket aberto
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

        # Permissões do canal de ticket
        overwrites = {
            guild.default_role: discord.PermissionOverwrite(read_messages=False),
            user: discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True),
            guild.me: discord.PermissionOverwrite(read_messages=True, send_messages=True, manage_channels=True, manage_permissions=True)
        }

        if support_role:
            overwrites[support_role] = discord.PermissionOverwrite(read_messages=True, send_messages=True, attach_files=True, embed_links=True)

        channel_name = f"ticket-{user.name[:15]}"
        try:
            ticket_channel = await guild.create_text_channel(
                name=channel_name,
                category=category if isinstance(category, discord.CategoryChannel) else None,
                overwrites=overwrites,
                reason=f"Abertura de ticket por {user.name}"
            )
        except discord.Forbidden:
            return await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", "O bot não possui permissão para criar canais de texto ou categorias."),
                ephemeral=True
            )

        # Salva no banco de dados
        ticket_id = await db.create_ticket(guild.id, user.id, ticket_channel.id)

        # Envia mensagem inicial dentro do canal privado
        welcome_embed = base_embed(
            f"🎫 Ticket #{ticket_id} - Suporte Riften",
            f"Olá {user.mention}, seja bem-vindo ao seu atendimento!\n\n"
            f"📌 **Descreva detalhadamente o seu problema ou solicitação.**\n"
            f"Nossa equipe de atendimento foi notificada e responderá o mais breve possível.\n\n"
            f"Utilize os botões abaixo para gerenciar o ticket:"
        )

        mention_str = f"{user.mention} " + (support_role.mention if support_role else "")
        await ticket_channel.send(content=mention_str, embed=welcome_embed, view=TicketControlView())

        await interaction.followup.send(
            embed=success_embed("Ticket Criado!", f"Seu atendimento foi iniciado em {ticket_channel.mention}."),
            ephemeral=True
        )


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
        descricao: str = "Precisa de ajuda, suporte técnico, tirar dúvidas ou falar com a administração?\nClique no botão abaixo para abrir um ticket privado!"
    ):
        await interaction.response.defer(ephemeral=True)

        embed = base_embed(
            f"📩 {titulo}",
            f"{descricao}\n\n*Clique no botão verde abaixo para iniciar seu atendimento individual.*"
        )
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3256/3256012.png")

        await interaction.channel.send(embed=embed, view=TicketLaunchView())
        await interaction.followup.send(
            embed=success_embed("Painel Enviado", "O painel de tickets foi publicado neste canal com sucesso!"),
            ephemeral=True
        )


async def setup(bot: commands.Bot):
    cog = TicketsCog(bot)
    await bot.add_cog(cog)
