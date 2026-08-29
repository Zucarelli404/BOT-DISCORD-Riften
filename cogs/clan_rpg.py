"""
Cog de Gestão de Clã, Facção, RPG, Patentes e Presença em Eventos para o Bot Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from database.db import db
from utils.embeds import clan_embed, success_embed, error_embed, base_embed, warning_embed


class EventAttendanceView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    async def _update_event_embed(self, interaction: discord.Interaction, event_id: int):
        event = await db.get_event(event_id)
        if not event:
            return

        attendees = await db.get_event_attendees(event_id)
        confirmed = []
        absent = []
        excused = []

        guild = interaction.guild
        for a in attendees:
            m = guild.get_member(a["user_id"])
            name = m.mention if m else f"<@{a['user_id']}>"
            if a["status"] == "confirmed":
                confirmed.append(name)
            elif a["status"] == "absent":
                absent.append(name)
            elif a["status"] == "excused":
                excused.append(name)

        embed = clan_embed(
            f"📅 Evento / Missão: {event['title']}",
            f"{event.get('description', '')}\n\n"
            f"👑 **Organizador:** <@{event['creator_id']}>\n"
            f"📌 **Status:** `{'🟢 Aberto para Confirmações' if event['status'] == 'active' else '🔴 Encerrado'}`\n"
            f"───────────────────────────"
        )
        embed.add_field(name=f"✅ Confirmados ({len(confirmed)})", value="\n".join(confirmed) if confirmed else "*Ninguém ainda*", inline=True)
        embed.add_field(name=f"❌ Ausentes ({len(absent)})", value="\n".join(absent) if absent else "*Ninguém*", inline=True)
        embed.add_field(name=f"❔ Justificados ({len(excused)})", value="\n".join(excused) if excused else "*Nenhum*", inline=True)

        if interaction.message:
            await interaction.message.edit(embed=embed)

    @discord.ui.button(label="Confirmar Presença", style=discord.ButtonStyle.success, emoji="✅", custom_id="event_btn:confirm")
    async def confirm_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        event = await db.get_event_by_message(interaction.message.id)
        if not event:
            return await interaction.followup.send(embed=error_embed("Erro", "Evento não encontrado no banco de dados."), ephemeral=True)

        if event["status"] != "active":
            return await interaction.followup.send(embed=warning_embed("Evento Encerrado", "Este evento já foi finalizado."), ephemeral=True)

        await db.set_attendance(event["event_id"], interaction.user.id, interaction.guild_id, "confirmed")
        await self._update_event_embed(interaction, event["event_id"])
        await interaction.followup.send(embed=success_embed("Presença Confirmada!", "Sua presença foi confirmada para este evento."), ephemeral=True)

    @discord.ui.button(label="Ausente", style=discord.ButtonStyle.danger, emoji="❌", custom_id="event_btn:absent")
    async def absent_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        event = await db.get_event_by_message(interaction.message.id)
        if not event:
            return await interaction.followup.send(embed=error_embed("Erro", "Evento não encontrado."), ephemeral=True)

        if event["status"] != "active":
            return await interaction.followup.send(embed=warning_embed("Evento Encerrado", "Este evento já foi finalizado."), ephemeral=True)

        await db.set_attendance(event["event_id"], interaction.user.id, interaction.guild_id, "absent")
        await self._update_event_embed(interaction, event["event_id"])
        await interaction.followup.send(embed=warning_embed("Ausência Registrada", "Você marcou ausência neste evento."), ephemeral=True)

    @discord.ui.button(label="Justificar / Talvez", style=discord.ButtonStyle.secondary, emoji="❔", custom_id="event_btn:excused")
    async def excused_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        event = await db.get_event_by_message(interaction.message.id)
        if not event:
            return await interaction.followup.send(embed=error_embed("Erro", "Evento não encontrado."), ephemeral=True)

        if event["status"] != "active":
            return await interaction.followup.send(embed=warning_embed("Evento Encerrado", "Este evento já foi finalizado."), ephemeral=True)

        await db.set_attendance(event["event_id"], interaction.user.id, interaction.guild_id, "excused")
        await self._update_event_embed(interaction, event["event_id"])
        await interaction.followup.send(embed=base_embed("Justificativa Anotada", "Você marcou justificativa/dúvida para este evento."), ephemeral=True)


class ClanRPGCog(commands.Cog, name="Gestão de Clã & RPG"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="cla_registrar", description="Cadastra ou atualiza um membro na hierarquia do Clã/Facção.")
    @app_commands.describe(
        membro="Membro a ser cadastrado no clã",
        nome_personagem="Nome do Personagem / Nick no RPG",
        patente="Patente inicial (ex: Recruta, Soldado, Capitão, etc.)",
        observacoes="Notas ou biografia rápida"
    )
    @app_commands.checks.has_permissions(manage_roles=True)
    async def cla_registrar(
        self,
        interaction: discord.Interaction,
        membro: discord.Member,
        nome_personagem: str,
        patente: str = "Recruta",
        observacoes: str = ""
    ):
        await interaction.response.defer()
        await db.register_or_update_clan_member(
            user_id=membro.id,
            guild_id=interaction.guild_id,
            char_name=nome_personagem,
            rank_name=patente,
            notes=observacoes
        )

        embed = success_embed(
            "Membro Cadastrado no Clã!",
            f"👤 **Membro:** {membro.mention}\n"
            f"🗡️ **Personagem:** `{nome_personagem}`\n"
            f"🎖️ **Patente:** `{patente}`\n"
            f"📝 **Notas:** {observacoes if observacoes else '*Nenhuma*'}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="cla_perfil", description="Exibe a ficha e informações de um membro do clã.")
    @app_commands.describe(membro="Membro cujo perfil deseja visualizar")
    async def cla_perfil(self, interaction: discord.Interaction, membro: Optional[discord.Member] = None):
        await interaction.response.defer()
        target = membro or interaction.user
        member_data = await db.get_clan_member(target.id, interaction.guild_id)

        if not member_data:
            return await interaction.followup.send(
                embed=error_embed("Não Encontrado", f"{target.mention} ainda não está registrado no clã. Use `/cla_registrar`."),
                ephemeral=True
            )

        embed = clan_embed(
            f"Ficha de Clã - {member_data['char_name']}",
            f"Informações de registro de {target.mention} em **{interaction.guild.name}**"
        )
        if target.display_avatar:
            embed.set_thumbnail(url=target.display_avatar.url)

        from cogs.guard_payroll import format_service_time
        tempo_servico = format_service_time(member_data.get("joined_at"))

        embed.add_field(name="🗡️ Personagem", value=f"`{member_data['char_name']}`", inline=True)
        embed.add_field(name="🎖️ Patente / Classe", value=f"`{member_data['rank_name']}`", inline=True)
        embed.add_field(name="⏱️ Tempo de Guarda", value=f"`{tempo_servico}`", inline=True)
        embed.add_field(name="🏆 Presenças em Missões", value=f"`{member_data['attendance_count']}`", inline=True)
        embed.add_field(name="📅 Data de Ingresso", value=f"`{str(member_data['joined_at'])[:10]}`", inline=True)

        # Busca dados de profissões
        prof_data = await db.get_member_professions(target.id, interaction.guild_id)
        if prof_data:
            g_prof = prof_data.get("gathering_prof")
            g_lvl = prof_data.get("gathering_level", "Novato")
            c_prof = prof_data.get("crafting_prof")
            c_lvl = prof_data.get("crafting_level", "Novato")

            g_text = f"**{g_prof}** *({g_lvl})*" if g_prof else "*Nenhuma*"
            c_text = f"**{c_prof}** *({c_lvl})*" if c_prof else "*Nenhuma*"

            embed.add_field(name="🌿 Coleta", value=g_text, inline=True)
            embed.add_field(name="🔨 Artesanato", value=c_text, inline=True)

        if member_data.get("notes"):
            embed.add_field(name="📜 Biografia / Notas", value=member_data['notes'], inline=False)

        await interaction.followup.send(embed=embed)

    @app_commands.command(name="cla_membros", description="Lista todos os membros do clã com suas patentes e pontuações.")
    async def cla_membros(self, interaction: discord.Interaction):
        await interaction.response.defer()
        members = await db.get_all_clan_members(interaction.guild_id)

        if not members:
            return await interaction.followup.send(
                embed=clan_embed("Membros do Clã", "Nenhum membro registrado no clã ainda."),
                ephemeral=True
            )

        embed = clan_embed(
            f"🛡️ Membros de {interaction.guild.name}",
            f"Total de membros registrados: **{len(members)}**\n───────────────────────────"
        )

        lines = []
        for i, m in enumerate(members, start=1):
            user_obj = interaction.guild.get_member(m["user_id"])
            user_tag = user_obj.mention if user_obj else f"<@{m['user_id']}>"
            lines.append(f"**{i}.** {user_tag} (`{m['char_name']}`) — **{m['rank_name']}** | 🏆 `{m['attendance_count']} presenças`")

        embed.description += "\n" + "\n".join(lines[:20])  # Limita aos primeiros 20 na visualização
        if len(members) > 20:
            embed.set_footer(text=f"Exibindo 20 de {len(members)} membros • Riften Bot")

        await interaction.followup.send(embed=embed)

    @app_commands.command(name="cla_promover", description="Promove um membro do clã para uma patente superior.")
    @app_commands.describe(membro="Membro a ser promovido", nova_patente="Nome da nova patente")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def cla_promover(self, interaction: discord.Interaction, membro: discord.Member, nova_patente: str):
        await interaction.response.defer()
        member_data = await db.get_clan_member(membro.id, interaction.guild_id)

        if not member_data:
            return await interaction.followup.send(
                embed=error_embed("Não Registrado", f"{membro.mention} não possui cadastro no clã."),
                ephemeral=True
            )

        old_rank = member_data["rank_name"]
        await db.set_clan_rank(membro.id, interaction.guild_id, nova_patente)

        # Se houver cargo com o nome da nova patente, tenta atribuir
        matching_role = discord.utils.get(interaction.guild.roles, name=nova_patente)
        role_synced = False
        if matching_role:
            try:
                await membro.add_roles(matching_role, reason=f"Promoção de Clã por {interaction.user.name}")
                role_synced = True
            except discord.Forbidden:
                pass

        embed = success_embed(
            "Membro Promovido! 🎉",
            f"⚔️ **Membro:** {membro.mention}\n"
            f"🔻 **Patente Anterior:** `{old_rank}`\n"
            f"🔺 **Nova Patente:** `{nova_patente}`\n"
            f"🎖️ **Cargo Discord Sincronizado:** {'Sim (' + matching_role.mention + ')' if role_synced else 'Não'}\n"
            f"👑 **Promovido por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="cla_rebaixar", description="Rebaixa a patente de um membro do clã.")
    @app_commands.describe(membro="Membro a ser rebaixado", nova_patente="Nome da nova patente")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def cla_rebaixar(self, interaction: discord.Interaction, membro: discord.Member, nova_patente: str):
        await interaction.response.defer()
        member_data = await db.get_clan_member(membro.id, interaction.guild_id)

        if not member_data:
            return await interaction.followup.send(
                embed=error_embed("Não Registrado", f"{membro.mention} não possui cadastro no clã."),
                ephemeral=True
            )

        old_rank = member_data["rank_name"]
        await db.set_clan_rank(membro.id, interaction.guild_id, nova_patente)

        embed = warning_embed(
            "Membro Rebaixado",
            f"⚔️ **Membro:** {membro.mention}\n"
            f"🔺 **Patente Anterior:** `{old_rank}`\n"
            f"🔻 **Nova Patente:** `{nova_patente}`\n"
            f"👑 **Responsável:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="evento_criar", description="Cria uma chamada/missão de evento do clã com lista de presenças interativa.")
    @app_commands.describe(
        titulo="Título da missão ou evento",
        descricao="Detalhes, data, horário e orientações aos membros"
    )
    @app_commands.checks.has_permissions(manage_events=True)
    async def evento_criar(self, interaction: discord.Interaction, titulo: str, descricao: str):
        await interaction.response.defer()

        embed = clan_embed(
            f"📅 Evento / Missão: {titulo}",
            f"{descricao}\n\n"
            f"👑 **Organizador:** {interaction.user.mention}\n"
            f"📌 **Status:** `🟢 Aberto para Confirmações`\n"
            f"───────────────────────────"
        )
        embed.add_field(name="✅ Confirmados (0)", value="*Ninguém ainda*", inline=True)
        embed.add_field(name="❌ Ausentes (0)", value="*Ninguém*", inline=True)
        embed.add_field(name="❔ Justificados (0)", value="*Nenhum*", inline=True)

        view = EventAttendanceView()
        msg = await interaction.channel.send(embed=embed, view=view)

        # Salva no banco de dados
        event_id = await db.create_event(
            guild_id=interaction.guild_id,
            title=titulo,
            description=descricao,
            creator_id=interaction.user.id,
            channel_id=interaction.channel_id,
            message_id=msg.id
        )

        await interaction.followup.send(
            embed=success_embed("Evento Criado com Sucesso!", f"O evento **#{event_id}** está aberto para confirmações no canal!"),
            ephemeral=True
        )

    @app_commands.command(name="evento_fechar", description="Encerra um evento e computa +1 presença para todos os membros confirmados.")
    @app_commands.describe(id_do_evento="ID do evento a ser encerrado")
    @app_commands.checks.has_permissions(manage_events=True)
    async def evento_fechar(self, interaction: discord.Interaction, id_do_evento: int):
        await interaction.response.defer()
        event = await db.get_event(id_do_evento)

        if not event or event["guild_id"] != interaction.guild_id:
            return await interaction.followup.send(embed=error_embed("Evento Não Encontrado", f"Não há evento com ID #{id_do_evento}."), ephemeral=True)

        if event["status"] == "closed":
            return await interaction.followup.send(embed=warning_embed("Já Finalizado", "Este evento já foi encerrado anteriormente."), ephemeral=True)

        # Fecha e computa presenças
        await db.close_event(id_do_evento)
        attendees = await db.get_event_attendees(id_do_evento)
        confirmed_count = sum(1 for a in attendees if a["status"] == "confirmed")

        embed = success_embed(
            f"Evento #{id_do_evento} Encerrado!",
            f"🏆 O evento **'{event['title']}'** foi finalizado com sucesso!\n"
            f"👥 **Total de Presenças Computadas:** `{confirmed_count}` membros confirmados ganharam +1 presença no perfil de clã."
        )
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    cog = ClanRPGCog(bot)
    await bot.add_cog(cog)
