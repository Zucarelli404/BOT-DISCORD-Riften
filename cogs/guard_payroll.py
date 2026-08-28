"""
Cog de Gestão de Pagamentos e Soldos da Guarda de Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_CLAN


class GuardPayrollCog(commands.Cog, name="Pagamentos da Guarda"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    async def _check_captain_permission(self, interaction: discord.Interaction) -> bool:
        """Verifica se o usuário é Capitão da Guarda ou Administrador."""
        if interaction.user.guild_permissions.administrator:
            return True

        settings = await db.get_guild_settings(interaction.guild_id) or {}
        role_capitao_id = settings.get("role_capitao_id")

        if not role_capitao_id:
            return interaction.user.guild_permissions.manage_roles

        role_capitao = interaction.guild.get_role(role_capitao_id)
        if role_capitao and role_capitao in interaction.user.roles:
            return True

        return False

    @app_commands.command(name="pagar_guarda", description="Emite o pagamento de soldo ou bônus para um guarda.")
    @app_commands.describe(
        guarda="Guarda que receberá o pagamento",
        valor="Quantidade de moedas/soldo",
        motivo="Motivo do pagamento (ex: Soldo Semanal, Patrulha Noturna, Bônus)",
        moeda="Nome da moeda (padrão: Moedas de Ouro)"
    )
    async def pagar_guarda(
        self,
        interaction: discord.Interaction,
        guarda: discord.Member,
        valor: int,
        motivo: str = "Soldo Regular",
        moeda: str = "Moedas de Ouro"
    ):
        await interaction.response.defer()

        if not await self._check_captain_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Capitães da Guarda** ou Administradores podem emitir pagamentos de soldo!"),
                ephemeral=True
            )

        if valor <= 0:
            return await interaction.followup.send(
                embed=error_embed("Valor Inválido", "O valor do pagamento deve ser maior que zero."),
                ephemeral=True
            )

        # Registra o pagamento no banco de dados
        payment_id = await db.add_guard_payment(
            guild_id=interaction.guild_id,
            guard_id=guarda.id,
            amount=valor,
            paid_by=interaction.user.id,
            reason=motivo,
            currency=moeda
        )

        total_acumulado = await db.get_guard_total_received(interaction.guild_id, guarda.id)

        # Embed de Recibo Oficial
        receipt_embed = clan_embed(
            f"💰 Recibo de Soldo #{payment_id} - Guarda de Riften",
            f"Pagamento emitido com sucesso pelos cofres da Capitania!"
        )
        receipt_embed.add_field(name="🛡️ Guarda Beneficiário", value=guarda.mention, inline=True)
        receipt_embed.add_field(name="👑 Capitão Emissor", value=interaction.user.mention, inline=True)
        receipt_embed.add_field(name="💵 Valor do Soldo", value=f"**{valor:,}** {moeda}", inline=True)
        receipt_embed.add_field(name="📜 Motivo / Descrição", value=motivo, inline=True)
        receipt_embed.add_field(name="🏦 Total Histórico Recebido", value=f"**{total_acumulado:,}** {moeda}", inline=True)

        if guarda.display_avatar:
            receipt_embed.set_thumbnail(url=guarda.display_avatar.url)

        await interaction.followup.send(embed=receipt_embed)

        # Envia comprovante por DM ao guarda
        try:
            dm_embed = clan_embed(
                "💰 Pagamento de Soldo Recebido!",
                f"Saudações, soldado {guarda.name}!\n\n"
                f"Você recebeu um pagamento de **{valor:,} {moeda}** referente a: *{motivo}*.\n"
                f"Emitido pelo Capitão {interaction.user.mention}."
            )
            await guarda.send(embed=dm_embed)
        except discord.HTTPException:
            pass

    @app_commands.command(name="pagar_folha_guarda", description="Efetua o pagamento do soldo em lote para todos os Guardas do servidor.")
    @app_commands.describe(
        valor_por_guarda="Valor que cada guarda receberá",
        motivo="Motivo do pagamento coletivo",
        moeda="Nome da moeda (padrão: Moedas de Ouro)"
    )
    async def pagar_folha_guarda(
        self,
        interaction: discord.Interaction,
        valor_por_guarda: int,
        motivo: str = "Folha de Pagamento Geral da Guarda",
        moeda: str = "Moedas de Ouro"
    ):
        await interaction.response.defer()

        if not await self._check_captain_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Capitães da Guarda** ou Administradores podem pagar a folha geral!"),
                ephemeral=True
            )

        if valor_por_guarda <= 0:
            return await interaction.followup.send(
                embed=error_embed("Valor Inválido", "O valor por guarda deve ser maior que zero."),
                ephemeral=True
            )

        guild = interaction.guild
        settings = await db.get_guild_settings(guild.id) or {}
        role_guarda_id = settings.get("role_guarda_id")
        role_guarda = guild.get_role(role_guarda_id) if role_guarda_id else None

        if not role_guarda:
            return await interaction.followup.send(
                embed=error_embed("Cargo Não Configurado", "O cargo de Guarda ainda não foi configurado com `/config_classes`."),
                ephemeral=True
            )

        guards = [m for m in role_guarda.members if not m.bot]

        if not guards:
            return await interaction.followup.send(
                embed=warning_embed("Nenhum Guarda Encontrado", f"Nenhum membro possui o cargo {role_guarda.mention} no momento."),
                ephemeral=True
            )

        total_pago = 0
        for g in guards:
            await db.add_guard_payment(
                guild_id=guild.id,
                guard_id=g.id,
                amount=valor_por_guarda,
                paid_by=interaction.user.id,
                reason=motivo,
                currency=moeda
            )
            total_pago += valor_por_guarda

        embed = success_embed(
            "Folha de Pagamento da Guarda Concluída! 🏰",
            f"O soldo foi distribuído com sucesso para toda a guarnição de Riften!\n\n"
            f"👥 **Total de Guardas Pagos:** `{len(guards)}`\n"
            f"💵 **Soldo Individual:** `{valor_por_guarda:,}` {moeda}\n"
            f"💰 **Total Geral Desembolsado:** `{total_pago:,}` {moeda}\n"
            f"📜 **Motivo:** {motivo}\n"
            f"👑 **Emitido por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="extrato_guarda", description="Exibe o histórico de pagamentos e soldos recebidos por um guarda.")
    @app_commands.describe(guarda="Guarda cujo extrato deseja consultar (padrão: você mesmo)")
    async def extrato_guarda(self, interaction: discord.Interaction, guarda: Optional[discord.Member] = None):
        await interaction.response.defer()
        target = guarda or interaction.user

        payments = await db.get_guard_payments(interaction.guild_id, target.id)
        total = await db.get_guard_total_received(interaction.guild_id, target.id)

        if not payments:
            return await interaction.followup.send(
                embed=clan_embed("Extrato de Soldos", f"{target.mention} ainda não possui registros de pagamentos de soldo."),
                ephemeral=True
            )

        embed = clan_embed(
            f"📜 Extrato de Soldos - {target.display_name}",
            f"Histórico financeiro na Guarda de Riften:\n"
            f"💰 **Total Acumulado:** `{total:,} {payments[0]['currency_name']}`\n"
            f"───────────────────────────"
        )
        if target.display_avatar:
            embed.set_thumbnail(url=target.display_avatar.url)

        lines = []
        for p in payments[:10]:
            data = str(p['created_at'])[:10]
            lines.append(f"• **+{p['amount']:,} {p['currency_name']}** — *{p['reason']}* ({data})")

        embed.description += "\n" + "\n".join(lines)
        if len(payments) > 10:
            embed.set_footer(text=f"Exibindo 10 de {len(payments)} pagamentos registrados")

        await interaction.followup.send(embed=embed)

    @app_commands.command(name="folha_historico", description="Exibe o relatório geral dos últimos pagamentos efetuados na Guarda.")
    async def folha_historico(self, interaction: discord.Interaction):
        await interaction.response.defer()

        if not await self._check_captain_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas os **Capitães da Guarda** ou Administradores podem visualizar o histórico geral da folha."),
                ephemeral=True
            )

        history = await db.get_guild_payroll_history(interaction.guild_id, limit=15)

        if not history:
            return await interaction.followup.send(
                embed=clan_embed("Histórico da Guarda", "Nenhum pagamento registrado no servidor ainda."),
                ephemeral=True
            )

        embed = clan_embed(
            "🏰 Livro de Registros - Pagamentos da Guarda",
            "Últimos lançamentos de soldos efetuados pela Capitania:\n───────────────────────────"
        )

        lines = []
        for h in history:
            data = str(h['created_at'])[:10]
            lines.append(f"• <@{h['guard_id']}>: **+{h['amount']:,} {h['currency_name']}** (*{h['reason']}*) por <@{h['paid_by']}> [{data}]")

        embed.description += "\n" + "\n".join(lines)
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(GuardPayrollCog(bot))
