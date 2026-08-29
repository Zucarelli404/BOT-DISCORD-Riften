"""
Cog de Administração e Configurações do Servidor para o Bot Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed


class AdminCog(commands.Cog, name="Administração"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="config_ver", description="Exibe as configurações atuais do bot neste servidor.")
    @app_commands.checks.has_permissions(administrator=True)
    async def config_ver(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        settings = await db.get_guild_settings(interaction.guild_id)

        if not settings:
            embed = base_embed("⚙️ Configurações do Servidor", "Nenhuma configuração definida ainda. Use os comandos `/config_...` para configurar.")
            return await interaction.followup.send(embed=embed, ephemeral=True)

        welcome_chan = f"<#{settings.get('welcome_channel_id')}>" if settings.get('welcome_channel_id') else "Não configurado"
        autorole = f"<@&{settings.get('autorole_id')}>" if settings.get('autorole_id') else "Não configurado"
        log_chan = f"<#{settings.get('log_channel_id')}>" if settings.get('log_channel_id') else "Não configurado"
        ticket_cat = f"<#{settings.get('ticket_category_id')}>" if settings.get('ticket_category_id') else "Não configurado"
        ticket_role = f"<@&{settings.get('ticket_support_role_id')}>" if settings.get('ticket_support_role_id') else "Não configurado"
        ticket_log = f"<#{settings.get('ticket_log_channel_id')}>" if settings.get('ticket_log_channel_id') else "Não configurado"
        role_cidadao = f"<@&{settings.get('role_cidadao_id')}>" if settings.get('role_cidadao_id') else "Não configurado"
        role_comerciante = f"<@&{settings.get('role_comerciante_id')}>" if settings.get('role_comerciante_id') else "Não configurado"
        role_guarda = f"<@&{settings.get('role_guarda_id')}>" if settings.get('role_guarda_id') else "Não configurado"
        role_capitao = f"<@&{settings.get('role_capitao_id')}>" if settings.get('role_capitao_id') else "Não configurado"
        guard_chan = f"<#{settings.get('guard_requests_channel_id')}>" if settings.get('guard_requests_channel_id') else "Não configurado"

        embed = base_embed(
            "⚙️ Configurações Atuais - Riften",
            "Abaixo estão os canais e cargos configurados para os módulos do bot:"
        )
        embed.add_field(name="👋 Boas-Vindas", value=welcome_chan, inline=True)
        embed.add_field(name="🎖️ Auto-Role (Entrada)", value=autorole, inline=True)
        embed.add_field(name="📜 Canal de Logs", value=log_chan, inline=True)
        embed.add_field(name="📁 Categoria de Tickets", value=ticket_cat, inline=True)
        embed.add_field(name="🛡️ Cargo de Suporte (Tickets)", value=ticket_role, inline=True)
        embed.add_field(name="📑 Logs de Tickets", value=ticket_log, inline=True)
        embed.add_field(name="🏛️ Cargo Cidadão", value=role_cidadao, inline=True)
        embed.add_field(name="💰 Cargo Comerciante", value=role_comerciante, inline=True)
        embed.add_field(name="⚔️ Cargo Guarda", value=role_guarda, inline=True)
        embed.add_field(name="👑 Cargo Capitão da Guarda", value=role_capitao, inline=True)
        embed.add_field(name="🏰 Quartel (Alistamentos)", value=guard_chan, inline=True)

        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="config_boasvindas", description="Define o canal de boas-vindas e o cargo automático de novos membros.")
    @app_commands.describe(
        canal="Canal de texto onde as mensagens de boas-vindas serão enviadas",
        cargo_inicial="Cargo que será dado automaticamente aos novos membros (Auto-Role)"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def config_boasvindas(
        self,
        interaction: discord.Interaction,
        canal: Optional[discord.TextChannel] = None,
        cargo_inicial: Optional[discord.Role] = None
    ):
        await interaction.response.defer(ephemeral=True)
        if not canal and not cargo_inicial:
            return await interaction.followup.send(
                embed=error_embed("Atenção", "Você precisa informar ao menos o canal ou o cargo inicial."),
                ephemeral=True
            )

        guild_id = interaction.guild_id
        if canal:
            await db.update_guild_setting(guild_id, "welcome_channel_id", canal.id)
        if cargo_inicial:
            await db.update_guild_setting(guild_id, "autorole_id", cargo_inicial.id)

        desc = []
        if canal:
            desc.append(f"• **Canal de Boas-Vindas:** {canal.mention}")
        if cargo_inicial:
            desc.append(f"• **Cargo Automático:** {cargo_inicial.mention}")

        embed = success_embed("Boas-Vindas Atualizadas", "\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="config_tickets", description="Define a categoria onde os tickets serão criados e o cargo da equipe.")
    @app_commands.describe(
        categoria="Categoria do Discord onde os canais privados de tickets serão criados",
        cargo_suporte="Cargo da equipe que terá acesso para atender os tickets",
        canal_logs="Canal para registro de logs de tickets fechados"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def config_tickets(
        self,
        interaction: discord.Interaction,
        categoria: Optional[discord.CategoryChannel] = None,
        cargo_suporte: Optional[discord.Role] = None,
        canal_logs: Optional[discord.TextChannel] = None
    ):
        await interaction.response.defer(ephemeral=True)
        guild_id = interaction.guild_id

        if not any([categoria, cargo_suporte, canal_logs]):
            return await interaction.followup.send(
                embed=error_embed("Atenção", "Forneça pelo menos uma opção para atualizar a configuração de tickets."),
                ephemeral=True
            )

        desc = []
        if categoria:
            await db.update_guild_setting(guild_id, "ticket_category_id", categoria.id)
            desc.append(f"• **Categoria de Tickets:** {categoria.name}")
        if cargo_suporte:
            await db.update_guild_setting(guild_id, "ticket_support_role_id", cargo_suporte.id)
            desc.append(f"• **Cargo de Atendimento:** {cargo_suporte.mention}")
        if canal_logs:
            await db.update_guild_setting(guild_id, "ticket_log_channel_id", canal_logs.id)
            desc.append(f"• **Canal de Logs de Tickets:** {canal_logs.mention}")

        embed = success_embed("Configuração de Tickets Atualizada", "\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="config_logs", description="Define o canal padrão de auditoria e logs de moderação.")
    @app_commands.describe(canal="Canal de texto para logs de moderação")
    @app_commands.checks.has_permissions(administrator=True)
    async def config_logs(self, interaction: discord.Interaction, canal: discord.TextChannel):
        await interaction.response.defer(ephemeral=True)
        await db.update_guild_setting(interaction.guild_id, "log_channel_id", canal.id)
        embed = success_embed("Canal de Logs Configurado", f"Os logs do sistema serão enviados em {canal.mention}.")
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="config_classes", description="Define os cargos das 3 classes do servidor: Cidadão, Comerciante e Guarda.")
    @app_commands.describe(
        cargo_cidadao="Cargo correspondente a Cidadão",
        cargo_comerciante="Cargo correspondente a Comerciante",
        cargo_guarda="Cargo correspondente a Guarda"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def config_classes(
        self,
        interaction: discord.Interaction,
        cargo_cidadao: Optional[discord.Role] = None,
        cargo_comerciante: Optional[discord.Role] = None,
        cargo_guarda: Optional[discord.Role] = None
    ):
        await interaction.response.defer(ephemeral=True)
        guild_id = interaction.guild_id

        if not any([cargo_cidadao, cargo_comerciante, cargo_guarda]):
            return await interaction.followup.send(
                embed=error_embed("Atenção", "Informe ao menos um cargo para configurar as classes."),
                ephemeral=True
            )

        desc = []
        if cargo_cidadao:
            await db.update_guild_setting(guild_id, "role_cidadao_id", cargo_cidadao.id)
            desc.append(f"• 🏛️ **Cidadão:** {cargo_cidadao.mention}")
        if cargo_comerciante:
            await db.update_guild_setting(guild_id, "role_comerciante_id", cargo_comerciante.id)
            desc.append(f"• 💰 **Comerciante:** {cargo_comerciante.mention}")
        if cargo_guarda:
            await db.update_guild_setting(guild_id, "role_guarda_id", cargo_guarda.id)
            desc.append(f"• ⚔️ **Guarda:** {cargo_guarda.mention}")

        embed = success_embed("Classes do Servidor Atualizadas", "\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(name="config_guarda", description="Configura o cargo de Capitão (quem pode aprovar) e o canal do Quartel/Alistamento.")
    @app_commands.describe(
        cargo_capitao="Cargo de Capitão da Guarda (únicos que podem aprovar guardas)",
        canal_alistamento="Canal onde os pedidos de alistamento da guarda serão enviados para análise"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def config_guarda(
        self,
        interaction: discord.Interaction,
        cargo_capitao: Optional[discord.Role] = None,
        canal_alistamento: Optional[discord.TextChannel] = None
    ):
        await interaction.response.defer(ephemeral=True)
        guild_id = interaction.guild_id

        if not cargo_capitao and not canal_alistamento:
            return await interaction.followup.send(
                embed=error_embed("Atenção", "Informe ao menos o cargo de Capitão ou o canal de alistamento."),
                ephemeral=True
            )

        desc = []
        if cargo_capitao:
            await db.update_guild_setting(guild_id, "role_capitao_id", cargo_capitao.id)
            desc.append(f"• 👑 **Cargo Capitão da Guarda:** {cargo_capitao.mention}")
        if canal_alistamento:
            await db.update_guild_setting(guild_id, "guard_requests_channel_id", canal_alistamento.id)
            desc.append(f"• 🏰 **Canal do Quartel (Alistamentos):** {canal_alistamento.mention}")

        embed = success_embed("Configuração da Guarda Atualizada", "\n".join(desc))
        await interaction.followup.send(embed=embed, ephemeral=True)

    @app_commands.command(
        name="sincronizar",
        description="[Admin] Força a limpeza de comandos antigos e sincronização imediata no Discord."
    )
    @app_commands.describe(modo="Tipo de sincronização: servidor (imediato) ou global")
    @app_commands.choices(
        modo=[
            app_commands.Choice(name="⚡ Servidor Atual (Instantâneo - Recomendado)", value="guild"),
            app_commands.Choice(name="🌍 Global (Pode demorar para propagar no Discord)", value="global"),
        ]
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def sincronizar(self, interaction: discord.Interaction, modo: app_commands.Choice[str] = None):
        await interaction.response.defer(ephemeral=True)
        tipo = modo.value if modo else "guild"
        guild = interaction.guild

        try:
            if tipo == "guild":
                self.bot.tree.copy_global_to(guild=guild)
                synced = await self.bot.tree.sync(guild=guild)
                embed = success_embed(
                    "Sincronização do Servidor Concluída! ⚡",
                    f"✅ **{len(synced)} Slash Commands** sincronizados e limpos instantaneamente no servidor **{guild.name}**!\n\n"
                    f"💡 *Se o seu aplicativo do Discord estiver em cache, pressione `Ctrl + R` no PC ou reinicie o aplicativo no celular.*"
                )
            else:
                synced = await self.bot.tree.sync()
                embed = success_embed(
                    "Sincronização Global Concluída! 🌍",
                    f"✅ **{len(synced)} Slash Commands** sincronizados globalmente na API do Discord!"
                )
            await interaction.followup.send(embed=embed, ephemeral=True)
        except Exception as e:
            await interaction.followup.send(embed=error_embed("Erro na Sincronização", f"`{e}`"), ephemeral=True)

    # Tratador de erros de permissão
    async def cog_app_command_error(self, interaction: discord.Interaction, error: app_commands.AppCommandError):
        if isinstance(error, app_commands.MissingPermissions):
            embed = error_embed("Acesso Negado", "Você precisa de permissão de **Administrador** para usar este comando.")
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)
        else:
            embed = error_embed("Erro ao Executar", f"Ocorreu um erro: `{str(error)}`")
            if interaction.response.is_done():
                await interaction.followup.send(embed=embed, ephemeral=True)
            else:
                await interaction.response.send_message(embed=embed, ephemeral=True)


async def setup(bot: commands.Bot):
    await bot.add_cog(AdminCog(bot))
