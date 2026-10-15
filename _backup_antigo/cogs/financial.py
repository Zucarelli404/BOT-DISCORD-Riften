"""
Cog de Gestão Financeira, Tesouraria e Cofre Real de Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional
from database.db import db
from utils.embeds import success_embed, error_embed, base_embed, clan_embed, warning_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_ERROR, COLOR_CLAN, ROLE_ID_GUARDA


async def check_financial_permission(interaction: discord.Interaction) -> bool:
    """Verifica se o usuário tem permissão de Administrador ou Capitão da Guarda."""
    if interaction.user.guild_permissions.administrator:
        return True

    settings = await db.get_guild_settings(interaction.guild_id) or {}
    role_capitao_id = settings.get("role_capitao_id")

    if role_capitao_id:
        role_capitao = interaction.guild.get_role(role_capitao_id)
        if role_capitao and role_capitao in interaction.user.roles:
            return True

    return interaction.user.guild_permissions.manage_guild


async def build_financial_embed(guild: discord.Guild) -> discord.Embed:
    """Constrói o Embed rico e dinâmico do Painel Financeiro."""
    summary = await db.get_treasury_summary(guild.id)
    history = await db.get_treasury_transactions(guild.id, limit=5)
    settings = await db.get_guild_settings(guild.id) or {}

    role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
    role_guarda = guild.get_role(role_guarda_id) if role_guarda_id else None
    guard_count = len([m for m in role_guarda.members if not m.bot]) if role_guarda else 0

    balance = summary["balance"]
    currency = summary["currency_name"]
    income = summary["total_income"]
    expenses = summary["total_expenses"]
    guards_paid = summary["total_guards_paid"]

    # Indicador de balanço
    bal_status = "🟢 Superávit / Estável" if balance >= 0 else "🔴 Déficit no Cofre"

    embed = clan_embed(
        "🏛️ Tesouraria & Cofre Real de Riften",
        f"Painel Central de Controle Financeiro, Arrecadação e Despesas da Cidade.\n\n"
        f"💰 **Saldo Atual no Cofre:** `{balance:,} {currency}`\n"
        f"📈 **Status Contábil:** `{bal_status}`\n"
        f"───────────────────────────"
    )

    embed.add_field(name="📥 Total Arrecadado", value=f"**+{income:,}** {currency}", inline=True)
    embed.add_field(name="📤 Total de Despesas", value=f"**-{expenses:,}** {currency}", inline=True)
    embed.add_field(name="🛡️ Folha da Guarda Paga", value=f"**{guards_paid:,}** {currency}", inline=True)

    embed.add_field(name="👥 Guardas Ativos", value=f"**{guard_count}** soldados", inline=True)
    embed.add_field(name="🏰 Guarda Status", value="Equipamento e Soldos em dia", inline=True)
    embed.add_field(name="👑 Gestão", value="Capitania & Administração", inline=True)

    # Últimas Movimentações
    if history:
        lines = []
        for t in history:
            sinal = "+" if t["type"] == "deposit" else "-"
            icon = "🟢" if t["type"] == "deposit" else "🔴"
            data = str(t["created_at"])[:10]
            lines.append(f"{icon} `{sinal}{t['amount']:,}` — *{t['description']}* (<@{t['performed_by']}> em {data})")
        embed.add_field(name="📜 Últimas Transações no Cofre", value="\n".join(lines), inline=False)
    else:
        embed.add_field(name="📜 Últimas Transações no Cofre", value="*Nenhuma movimentação registrada ainda.*", inline=False)

    embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/2953/2953363.png")
    if guild.icon:
        embed.set_footer(text=f"{guild.name} • Tesouraria Real", icon_url=guild.icon.url)

    return embed


# ==========================================
# MODAIS INTERATIVOS
# ==========================================
class DepositModal(discord.ui.Modal, title="Depositar Ouro no Cofre Real"):
    amount = discord.ui.TextInput(
        label="Quantidade de Moedas",
        placeholder="Ex: 5000",
        min_length=1,
        max_length=10,
        required=True
    )
    reason = discord.ui.TextInput(
        label="Origem / Motivo do Depósito",
        placeholder="Ex: Impostos do Mercado, Doação de Clã, Venda de Terras",
        max_length=150,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        if not self.amount.value.isdigit() or int(self.amount.value) <= 0:
            return await interaction.followup.send(embed=error_embed("Valor Inválido", "Digite um número inteiro positivo."), ephemeral=True)

        val = int(self.amount.value)
        await db.add_treasury_transaction(
            guild_id=interaction.guild_id,
            trans_type="deposit",
            amount=val,
            performed_by=interaction.user.id,
            description=self.reason.value
        )

        embed = success_embed(
            "Depósito Registrado no Cofre! 📥",
            f"💰 **Valor Depositado:** `+{val:,} Moedas de Ouro`\n"
            f"📜 **Origem:** {self.reason.value}\n"
            f"👤 **Registrado por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

        # Atualiza a mensagem do painel se aplicável
        if interaction.message:
            try:
                new_embed = await build_financial_embed(interaction.guild)
                await interaction.message.edit(embed=new_embed)
            except Exception:
                pass


class WithdrawModal(discord.ui.Modal, title="Registrar Despesa / Saque do Cofre"):
    amount = discord.ui.TextInput(
        label="Quantidade de Moedas a Retirar",
        placeholder="Ex: 2500",
        min_length=1,
        max_length=10,
        required=True
    )
    reason = discord.ui.TextInput(
        label="Destino / Motivo do Gasto",
        placeholder="Ex: Reforma das Muralhas, Banquete de Clã, Suprimentos",
        max_length=150,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        if not self.amount.value.isdigit() or int(self.amount.value) <= 0:
            return await interaction.followup.send(embed=error_embed("Valor Inválido", "Digite um número inteiro positivo."), ephemeral=True)

        val = int(self.amount.value)
        await db.add_treasury_transaction(
            guild_id=interaction.guild_id,
            trans_type="withdrawal",
            amount=val,
            performed_by=interaction.user.id,
            description=self.reason.value
        )

        embed = warning_embed(
            "Despesa Registrada no Cofre! 📤",
            f"💸 **Valor Retirado:** `-{val:,} Moedas de Ouro`\n"
            f"📜 **Destino:** {self.reason.value}\n"
            f"👤 **Autorizado por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

        if interaction.message:
            try:
                new_embed = await build_financial_embed(interaction.guild)
                await interaction.message.edit(embed=new_embed)
            except Exception:
                pass


class PayAllGuardsFromPanelModal(discord.ui.Modal, title="Pagamento Coletivo da Guarda"):
    amount = discord.ui.TextInput(
        label="Soldo Individual por Guarda",
        placeholder="Ex: 500",
        min_length=1,
        max_length=10,
        required=True
    )
    reason = discord.ui.TextInput(
        label="Motivo / Período",
        placeholder="Ex: Soldo Semanal da Tropa de Riften",
        max_length=150,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)

        if not self.amount.value.isdigit() or int(self.amount.value) <= 0:
            return await interaction.followup.send(embed=error_embed("Valor Inválido", "Digite um número válido."), ephemeral=True)

        val = int(self.amount.value)
        guild = interaction.guild
        settings = await db.get_guild_settings(guild.id) or {}
        role_guarda_id = settings.get("role_guarda_id") or ROLE_ID_GUARDA
        role_guarda = guild.get_role(role_guarda_id) if role_guarda_id else None

        if not role_guarda:
            return await interaction.followup.send(embed=error_embed("Erro", "Cargo de Guarda não configurado."), ephemeral=True)

        guards = [m for m in role_guarda.members if not m.bot]
        if not guards:
            return await interaction.followup.send(embed=warning_embed("Aviso", "Nenhum guarda ativo no momento."), ephemeral=True)

        total_disbursed = 0
        for g in guards:
            await db.add_guard_payment(
                guild_id=guild.id,
                guard_id=g.id,
                amount=val,
                paid_by=interaction.user.id,
                reason=self.reason.value
            )
            total_disbursed += val

        # Registra a saída no cofre
        await db.add_treasury_transaction(
            guild_id=guild.id,
            trans_type="guard_salary",
            amount=total_disbursed,
            performed_by=interaction.user.id,
            description=f"Folha Coletiva: {self.reason.value} ({len(guards)} guardas)"
        )

        embed = success_embed(
            "Folha de Pagamento Quitada! 🏰",
            f"👥 **Guardas Pagos:** `{len(guards)}`\n"
            f"💵 **Soldo por Soldado:** `{val:,} Moedas`\n"
            f"💰 **Total Debitado do Cofre:** `-{total_disbursed:,} Moedas`\n"
            f"📜 **Motivo:** {self.reason.value}"
        )
        await interaction.followup.send(embed=embed, ephemeral=True)

        if interaction.message:
            try:
                new_embed = await build_financial_embed(guild)
                await interaction.message.edit(embed=new_embed)
            except Exception:
                pass


# ==========================================
# VIEW PERSISTENTE DO PAINEL FINANCEIRO
# ==========================================
class FinancialPanelView(discord.ui.View):
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(label="Depositar Ouro", style=discord.ButtonStyle.success, emoji="📥", custom_id="fin_btn:deposit")
    async def deposit_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await check_financial_permission(interaction):
            return await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem movimentar o cofre!"),
                ephemeral=True
            )
        await interaction.response.send_modal(DepositModal())

    @discord.ui.button(label="Registrar Despesa", style=discord.ButtonStyle.danger, emoji="📤", custom_id="fin_btn:withdraw")
    async def withdraw_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await check_financial_permission(interaction):
            return await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem movimentar o cofre!"),
                ephemeral=True
            )
        await interaction.response.send_modal(WithdrawModal())

    @discord.ui.button(label="Pagar Folha Geral", style=discord.ButtonStyle.primary, emoji="🏰", custom_id="fin_btn:pay_all")
    async def pay_all_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not await check_financial_permission(interaction):
            return await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem autorizar a folha de pagamento!"),
                ephemeral=True
            )
        await interaction.response.send_modal(PayAllGuardsFromPanelModal())

    @discord.ui.button(label="Extrato Detalhado", style=discord.ButtonStyle.secondary, emoji="📑", custom_id="fin_btn:statement")
    async def statement_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)

        if not await check_financial_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem consultar o extrato completo!"),
                ephemeral=True
            )

        history = await db.get_treasury_transactions(interaction.guild_id, limit=15)
        if not history:
            return await interaction.followup.send(
                embed=clan_embed("Extrato da Tesouraria", "Nenhuma transação financeira registrada no cofre até o momento."),
                ephemeral=True
            )

        embed = clan_embed(
            "📑 Extrato Geral da Tesouraria Real",
            "Últimos 15 lançamentos contábeis no Cofre de Riften:\n───────────────────────────"
        )
        lines = []
        for t in history:
            sinal = "+" if t["type"] == "deposit" else "-"
            icon = "🟢" if t["type"] == "deposit" else "🔴"
            data = str(t["created_at"])[:16]
            lines.append(f"{icon} `{sinal}{t['amount']:,}` — **{t['description']}** | <@{t['performed_by']}> ({data})")

        embed.description += "\n" + "\n".join(lines)
        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(label="Atualizar Painel", style=discord.ButtonStyle.secondary, emoji="🔄", custom_id="fin_btn:refresh")
    async def refresh_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        new_embed = await build_financial_embed(interaction.guild)
        await interaction.message.edit(embed=new_embed, view=self)
        await interaction.followup.send(embed=success_embed("Painel Atualizado!", "As métricas e saldos do cofre foram recarregados."), ephemeral=True)


class FinancialCog(commands.Cog, name="Gestão Financeira"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="painel_financeiro", description="Publica o Painel Interativo de Gestão Financeira e Tesouraria.")
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_financeiro(self, interaction: discord.Interaction):
        await interaction.response.defer(ephemeral=True)
        embed = await build_financial_embed(interaction.guild)
        view = FinancialPanelView()

        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(embed=success_embed("Painel Financeiro Publicado!", "O painel foi enviado no canal com sucesso."), ephemeral=True)

    @app_commands.command(name="tesouro_depositar", description="Deposita uma quantia de moedas no Cofre Real de Riften.")
    @app_commands.describe(valor="Quantidade de moedas a depositar", motivo="Origem do valor (imposto, doação, venda)")
    async def tesouro_depositar(self, interaction: discord.Interaction, valor: int, motivo: str):
        await interaction.response.defer()

        if not await check_financial_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem movimentar o cofre!"),
                ephemeral=True
            )

        if valor <= 0:
            return await interaction.followup.send(embed=error_embed("Valor Inválido", "O valor deve ser maior que zero."), ephemeral=True)

        await db.add_treasury_transaction(
            guild_id=interaction.guild_id,
            trans_type="deposit",
            amount=valor,
            performed_by=interaction.user.id,
            description=motivo
        )

        vault = await db.get_vault(interaction.guild_id)
        embed = success_embed(
            "Depósito Confirmado no Cofre! 📥",
            f"💰 **Valor Depositado:** `+{valor:,} Moedas de Ouro`\n"
            f"📜 **Origem:** {motivo}\n"
            f"🏦 **Novo Saldo do Cofre:** `{vault['balance']:,} Moedas de Ouro`\n"
            f"👑 **Registrado por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(name="tesouro_sacar", description="Registra uma despesa ou saque do Cofre Real.")
    @app_commands.describe(valor="Quantidade de moedas a retirar", motivo="Destino do valor (obras, suprimentos, etc)")
    async def tesouro_sacar(self, interaction: discord.Interaction, valor: int, motivo: str):
        await interaction.response.defer()

        if not await check_financial_permission(interaction):
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas Administradores ou Capitães podem movimentar o cofre!"),
                ephemeral=True
            )

        if valor <= 0:
            return await interaction.followup.send(embed=error_embed("Valor Inválido", "O valor deve ser maior que zero."), ephemeral=True)

        await db.add_treasury_transaction(
            guild_id=interaction.guild_id,
            trans_type="withdrawal",
            amount=valor,
            performed_by=interaction.user.id,
            description=motivo
        )

        vault = await db.get_vault(interaction.guild_id)
        embed = warning_embed(
            "Despesa Registrada no Cofre! 📤",
            f"💸 **Valor Retirado:** `-{valor:,} Moedas de Ouro`\n"
            f"📜 **Destino:** {motivo}\n"
            f"🏦 **Saldo Restante no Cofre:** `{vault['balance']:,} Moedas de Ouro`\n"
            f"👑 **Autorizado por:** {interaction.user.mention}"
        )
        await interaction.followup.send(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(FinancialCog(bot))
