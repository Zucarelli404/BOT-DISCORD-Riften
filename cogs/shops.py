"""
Cog de Gestão de Comércios, Lojas à Venda e Trabalhadores Reais de Riften.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List
from database.db import db
from utils.embeds import base_embed, success_embed, error_embed, warning_embed, clan_embed
from config import COLOR_DEFAULT, COLOR_SUCCESS, COLOR_WARNING, COLOR_ERROR, COLOR_CLAN


# Categorias de Comércios Temáticos
SHOP_CATEGORIES = [
    "⚔️ Ferraria & Armaria",
    "🧪 Alquimia & Poções",
    "🍺 Taverna & Hospedaria",
    "🧵 Alfaiataria & Couro",
    "🪵 Carpintaria & Marcenaria",
    "📦 Armazém Geral & Mercearia",
    "💎 Joalheria & Encantamentos",
    "🥖 Padaria & Confeitaria",
    "🏹 Arqueria & Caça",
    "🏛️ Outros Ofícios"
]


# ==========================================
# MODAIS INTERATIVOS
# ==========================================
class ShopDepositModal(discord.ui.Modal, title="Depositar no Caixa do Comércio"):
    shop_id_input = discord.ui.TextInput(
        label="ID do Comércio",
        placeholder="Ex: 1",
        min_length=1,
        max_length=5,
        required=True
    )
    amount = discord.ui.TextInput(
        label="Quantidade de Moedas",
        placeholder="Ex: 1000",
        min_length=1,
        max_length=10,
        required=True
    )
    reason = discord.ui.TextInput(
        label="Motivo / Origem do Lucro",
        placeholder="Ex: Venda de armaduras, Faturamento do dia",
        max_length=120,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            shop_id = int(self.shop_id_input.value.strip())
            valor = int(self.amount.value.strip())
            if valor <= 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Valor Inválido", "Informe um ID e um valor numérico positivo!"),
                ephemeral=True
            )
            return

        shop = await db.get_shop(shop_id)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Comércio não encontrado", f"Não existe loja com ID `#{shop_id}` neste servidor."),
                ephemeral=True
            )
            return

        # Checa se é o dono ou admin
        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Você não é o proprietário desta loja!"),
                ephemeral=True
            )
            return

        await db.add_shop_transaction(
            shop_id=shop_id,
            guild_id=interaction.guild_id,
            trans_type="deposit",
            amount=valor,
            performed_by=interaction.user.id,
            description=self.reason.value.strip()
        )

        novo_saldo = shop["balance"] + valor
        embed = success_embed(
            "Depósito no Caixa Realizado!",
            f"💰 Foram adicionadas **{valor:,} moedas** ao caixa de **{shop['name']}**.\n"
            f"📊 **Novo Saldo do Caixa:** `{novo_saldo:,} moedas`\n"
            f"📝 **Motivo:** *{self.reason.value.strip()}*"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


class ShopWithdrawModal(discord.ui.Modal, title="Sacar do Caixa do Comércio"):
    shop_id_input = discord.ui.TextInput(
        label="ID do Comércio",
        placeholder="Ex: 1",
        min_length=1,
        max_length=5,
        required=True
    )
    amount = discord.ui.TextInput(
        label="Quantidade de Moedas para Saque",
        placeholder="Ex: 500",
        min_length=1,
        max_length=10,
        required=True
    )
    reason = discord.ui.TextInput(
        label="Destino / Motivo do Saque",
        placeholder="Ex: Retirada de Lucro do Proprietário, Compra de Insumos",
        max_length=120,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            shop_id = int(self.shop_id_input.value.strip())
            valor = int(self.amount.value.strip())
            if valor <= 0:
                raise ValueError
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("Valor Inválido", "Informe um ID e um valor numérico positivo!"),
                ephemeral=True
            )
            return

        shop = await db.get_shop(shop_id)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Comércio não encontrado", f"Não existe loja com ID `#{shop_id}` neste servidor."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Você não é o proprietário desta loja!"),
                ephemeral=True
            )
            return

        if shop["balance"] < valor:
            await interaction.response.send_message(
                embed=error_embed(
                    "Saldo Insuficiente",
                    f"A loja **{shop['name']}** possui apenas `{shop['balance']:,} moedas` no caixa."
                ),
                ephemeral=True
            )
            return

        await db.add_shop_transaction(
            shop_id=shop_id,
            guild_id=interaction.guild_id,
            trans_type="withdrawal",
            amount=valor,
            performed_by=interaction.user.id,
            description=self.reason.value.strip()
        )

        novo_saldo = shop["balance"] - valor
        embed = success_embed(
            "Saque Realizado com Sucesso!",
            f"💸 Foram retiradas **{valor:,} moedas** do caixa de **{shop['name']}**.\n"
            f"📊 **Novo Saldo Restante:** `{novo_saldo:,} moedas`\n"
            f"📝 **Motivo:** *{self.reason.value.strip()}*"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


class ShopWorkLogModal(discord.ui.Modal, title="Bater Ponto / Registrar Turno"):
    shop_id_input = discord.ui.TextInput(
        label="ID da Loja em que Trabalha",
        placeholder="Ex: 1",
        min_length=1,
        max_length=5,
        required=True
    )
    work_type = discord.ui.TextInput(
        label="Tipo de Trabalho Realizado",
        placeholder="Ex: Forja de Armas, Atendimento no Balcão, Coleta de Minérios",
        max_length=50,
        required=True
    )
    notes = discord.ui.TextInput(
        label="Relatório / Descrição do Serviço",
        placeholder="Ex: Fabriquei 15 espadas de ferro e organizei as prateleiras.",
        style=discord.TextStyle.paragraph,
        max_length=300,
        required=True
    )

    async def on_submit(self, interaction: discord.Interaction):
        try:
            shop_id = int(self.shop_id_input.value.strip())
        except ValueError:
            await interaction.response.send_message(
                embed=error_embed("ID Inválido", "O ID do comércio precisa ser numérico."),
                ephemeral=True
            )
            return

        shop = await db.get_shop(shop_id)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Comércio não encontrado", "Loja inexistente neste servidor."),
                ephemeral=True
            )
            return

        emp = await db.get_employee(shop_id, interaction.user.id)
        if not emp:
            await interaction.response.send_message(
                embed=error_embed(
                    "Não Contratado",
                    f"Você não possui contrato de trabalho ativo na loja **{shop['name']}**.\n"
                    f"Peça ao proprietário (<@{shop['owner_id'] if shop['owner_id'] else 'Reino'}>) para registrá-lo com `/loja_contratar`."
                ),
                ephemeral=True
            )
            return

        await db.log_shop_work(
            shop_id=shop_id,
            guild_id=interaction.guild_id,
            user_id=interaction.user.id,
            work_type=self.work_type.value.strip(),
            notes=self.notes.value.strip()
        )

        embed = success_embed(
            "Turno de Trabalho Registrado!",
            f"⚒️ **Trabalhador:** {interaction.user.mention} (`{emp['job_title']}`)\n"
            f"🏪 **Comércio:** **{shop['name']}**\n"
            f"📋 **Função / Tarefa:** {self.work_type.value.strip()}\n"
            f"📝 **Relatório:** *{self.notes.value.strip()}*\n\n"
            f"📈 **Total de Turnos Concluídos:** `{emp['total_shifts'] + 1}`"
        )
        await interaction.response.send_message(embed=embed, ephemeral=True)


# ==========================================
# VIEWS PERSISTENTES & INTERATIVAS
# ==========================================
class RealEstateCatalogView(discord.ui.View):
    """Painel público de catálogo de imóveis e lojas à venda."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="🏪 Ver Lojas à Venda",
        style=discord.ButtonStyle.primary,
        custom_id="riften:realestate:browse",
        emoji="📜"
    )
    async def browse_shops(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        shops = await db.get_shops_for_sale(interaction.guild_id)
        if not shops:
            await interaction.followup.send(
                embed=warning_embed(
                    "Nenhum Imóvel à Venda",
                    "No momento não há lojas ou terrenos comerciais disponíveis para compra no mercado de Riften."
                ),
                ephemeral=True
            )
            return

        embed = clan_embed(
            "🏷️ Catálogo de Lojas & Comércios à Venda - Riften",
            "Confira os estabelecimentos comerciais disponíveis para aquisição imediata:"
        )

        for s in shops[:12]:
            owner_text = f"<@{s['owner_id']}>" if s["owner_id"] else "👑 *Propriedade Real / Sem Dono*"
            desc = s["description"] or "*Sem descrição cadastrada.*"
            embed.add_field(
                name=f"🏪 #{s['shop_id']} — {s['name']} ({s['category']})",
                value=(
                    f"💰 **Preço:** `{s['sale_price']:,} moedas`\n"
                    f"👑 **Vendedor:** {owner_text}\n"
                    f"⭐ **Nível:** {s['level']} | 📦 **Caixa:** `{s['balance']:,} moedas`\n"
                    f"📝 **Detalhes:** {desc}\n"
                    f"👉 *Para comprar digite:* `/loja_comprar id_loja:{s['shop_id']}`"
                ),
                inline=False
            )

        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="⚒️ Meus Empregos",
        style=discord.ButtonStyle.secondary,
        custom_id="riften:realestate:my_jobs",
        emoji="💼"
    )
    async def my_jobs(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.defer(ephemeral=True)
        jobs = await db.get_user_employments(interaction.guild_id, interaction.user.id)
        if not jobs:
            await interaction.followup.send(
                embed=warning_embed(
                    "Sem Empregos Ativos",
                    "Você ainda não foi contratado por nenhuma loja comercial. Procure um comerciante local para conseguir trabalho!"
                ),
                ephemeral=True
            )
            return

        embed = clan_embed(
            f"💼 Carteira de Trabalho de {interaction.user.display_name}",
            "Aqui estão os estabelecimentos onde você possui contrato formal de trabalho:"
        )

        for j in jobs:
            embed.add_field(
                name=f"🏪 {j['shop_name']} ({j['shop_category']})",
                value=(
                    f"🏷️ **Função:** `{j['job_title']}`\n"
                    f"💰 **Salário Acordado:** `{j['salary']:,} moedas/turno`\n"
                    f"⏱️ **Turnos Trabalhados:** `{j['total_shifts']}`\n"
                    f"💵 **Total Já Recebido:** `{j['total_earned']:,} moedas`\n"
                    f"👑 **Proprietário:** <@{j['owner_id'] if j['owner_id'] else 'Reino'}>"
                ),
                inline=False
            )

        await interaction.followup.send(embed=embed, ephemeral=True)

    @discord.ui.button(
        label="⏱️ Bater Ponto / Turno",
        style=discord.ButtonStyle.success,
        custom_id="riften:realestate:clock_in",
        emoji="🔨"
    )
    async def clock_in_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ShopWorkLogModal())


class ShopManagementView(discord.ui.View):
    """Painel de Gestão da Loja com botões rápidos para o Dono e Funcionários."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Depositar Caixa",
        style=discord.ButtonStyle.success,
        custom_id="riften:shop:deposit",
        emoji="📥"
    )
    async def deposit_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ShopDepositModal())

    @discord.ui.button(
        label="Sacar Lucro",
        style=discord.ButtonStyle.danger,
        custom_id="riften:shop:withdraw",
        emoji="📤"
    )
    async def withdraw_button(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ShopWithdrawModal())

    @discord.ui.button(
        label="Bater Ponto",
        style=discord.ButtonStyle.primary,
        custom_id="riften:shop:clock_in",
        emoji="🔨"
    )
    async def clock_in(self, interaction: discord.Interaction, button: discord.ui.Button):
        await interaction.response.send_modal(ShopWorkLogModal())


# ==========================================
# COG PRINCIPAL DE COMÉRCIOS
# ==========================================
class ShopsCog(commands.Cog, name="Comércios & Trabalhadores"):
    """Módulo completo para controle de comércios, lojas à venda e contratação de trabalhadores reais."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ----------------------------------------------------
    # COMANDOS ADMINISTRATIVOS DO REINO / STAFF
    # ----------------------------------------------------
    @app_commands.command(
        name="loja_criar",
        description="[Admin] Cria um novo comércio/imóvel no servidor para venda ou posse inicial."
    )
    @app_commands.describe(
        nome="Nome do estabelecimento comercial",
        categoria="Ramo de atividade (ex: Ferraria, Alquimia, Taverna, Armazém)",
        preco_venda="Preço de venda em moedas de ouro (0 = não está à venda)",
        descricao="História, localização ou especialidade do comércio",
        dono="Membro que iniciará como dono (opcional, deixe vazio para ser do Reino)"
    )
    async def loja_criar(
        self,
        interaction: discord.Interaction,
        nome: str,
        categoria: str,
        preco_venda: int = 0,
        descricao: str = "",
        dono: Optional[discord.Member] = None
    ):
        if not interaction.user.guild_permissions.administrator and not interaction.user.guild_permissions.manage_guild:
            await interaction.response.send_message(
                embed=error_embed("Permissão Negada", "Apenas administradores podem fundar novos estabelecimentos comerciais."),
                ephemeral=True
            )
            return

        is_for_sale = 1 if preco_venda > 0 and dono is None else 0
        owner_id = dono.id if dono else None

        shop_id = await db.create_shop(
            guild_id=interaction.guild_id,
            name=nome.strip(),
            category=categoria.strip(),
            description=descricao.strip(),
            sale_price=max(0, preco_venda),
            owner_id=owner_id,
            is_for_sale=is_for_sale
        )

        embed = success_embed(
            "Novo Estabelecimento Comercial Fundado!",
            f"🏪 **Comércio:** **{nome.strip()}** (ID: `#{shop_id}`)\n"
            f"🏷️ **Categoria:** `{categoria.strip()}`\n"
            f"👑 **Proprietário:** {dono.mention if dono else '👑 *Reino de Riften (Disponível para Compra)*'}\n"
            f"💰 **Preço de Venda:** `{preco_venda:,} moedas` ({'🟢 À Venda' if is_for_sale else '🔴 Não anunciado'})\n"
            f"📝 **Descrição:** {descricao.strip() or '*Nenhuma descrição informada.*'}"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_deletar",
        description="[Admin] Deleta permanentemente um comércio do banco de dados."
    )
    @app_commands.describe(id_loja="ID numérico da loja a ser excluída")
    async def loja_deletar(self, interaction: discord.Interaction, id_loja: int):
        if not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Permissão Negada", "Apenas administradores podem demolir lojas."),
                ephemeral=True
            )
            return

        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja Inexistente", f"Nenhum comércio com ID `#{id_loja}` foi encontrado."),
                ephemeral=True
            )
            return

        await db.delete_shop(id_loja)
        await interaction.response.send_message(
            embed=success_embed(
                "Comércio Removido",
                f"O estabelecimento **{shop['name']}** (ID: `#{id_loja}`) foi excluído com sucesso."
            ),
            ephemeral=True
        )

    @app_commands.command(
        name="painel_imoveis",
        description="Publica o Painel Geral de Lojas & Comércios à Venda no canal."
    )
    async def painel_imoveis(self, interaction: discord.Interaction):
        """Envia o catálogo visual interativo de imóveis de Riften."""
        if not interaction.user.guild_permissions.manage_guild and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Permissão Negada", "Você não tem permissão para publicar este painel."),
                ephemeral=True
            )
            return

        await interaction.response.defer(ephemeral=True)
        shops_for_sale = await db.get_shops_for_sale(interaction.guild_id)
        total_shops = len(await db.get_guild_shops(interaction.guild_id))

        embed = clan_embed(
            "🏰 Mercado Imobiliário & Estabelecimentos Comerciais - Riften",
            "Seja dono do seu próprio negócio! Adquira estabelecimentos, monte sua equipe de trabalhadores reais, fabrique mercadorias e lucre no comércio da cidade.\n\n"
            f"🏪 **Total de Comércios no Reino:** `{total_shops}`\n"
            f"🏷️ **Lojas Disponíveis à Venda:** `{len(shops_for_sale)}`\n"
            f"───────────────────────────\n"
            "Clique nos botões abaixo para ver as ofertas disponíveis ou acessar seus empregos."
        )

        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3081/3081840.png")
        await interaction.channel.send(embed=embed, view=RealEstateCatalogView())
        await interaction.followup.send("✅ Painel Imobiliário publicado com sucesso!", ephemeral=True)

    # ----------------------------------------------------
    # COMPRA E VENDA DE COMÉRCIOS PELOS JOGADORES
    # ----------------------------------------------------
    @app_commands.command(
        name="loja_comprar",
        description="Adquire uma loja/estabelecimento que está anunciada à venda."
    )
    @app_commands.describe(id_loja="ID do estabelecimento comercial à venda")
    async def loja_comprar(self, interaction: discord.Interaction, id_loja: int):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Comércio não encontrado", f"Não foi encontrada loja com ID `#{id_loja}`."),
                ephemeral=True
            )
            return

        if not shop["is_for_sale"]:
            await interaction.response.send_message(
                embed=error_embed("Indisponível", f"A loja **{shop['name']}** não está anunciada à venda no momento."),
                ephemeral=True
            )
            return

        if shop["owner_id"] == interaction.user.id:
            await interaction.response.send_message(
                embed=warning_embed("Você já é o Dono!", "Você já é o proprietário deste estabelecimento."),
                ephemeral=True
            )
            return

        antigo_dono_id = shop["owner_id"]
        preco = shop["sale_price"]

        # Transfere a posse e retira da venda
        await db.update_shop_owner(id_loja, interaction.user.id, reset_sale=True)

        # Registra transação na contabilidade da loja
        await db.add_shop_transaction(
            shop_id=id_loja,
            guild_id=interaction.guild_id,
            trans_type="purchase",
            amount=preco,
            performed_by=interaction.user.id,
            description=f"Aquisição de propriedade por {interaction.user.display_name} ({preco:,} moedas)"
        )

        embed = success_embed(
            "🎉 Parabéns! Você é o novo Proprietário!",
            f"🏪 **Comércio:** **{shop['name']}** (`{shop['category']}`)\n"
            f"💰 **Valor Pago:** `{preco:,} moedas`\n"
            f"👑 **Novo Dono:** {interaction.user.mention}\n"
            f"📜 **Antigo Proprietário:** {f'<@{antigo_dono_id}>' if antigo_dono_id else '👑 *Reino de Riften*'}\n\n"
            f"💡 *Use `/painel_loja id_loja:{id_loja}` para gerenciar seu novo negócio e contratar funcionários!*"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_vender",
        description="Coloca o seu comércio à venda no Mercado Imobiliário por um preço estipulado."
    )
    @app_commands.describe(
        id_loja="ID do seu comércio",
        preco="Preço de venda em moedas de ouro"
    )
    async def loja_vender(self, interaction: discord.Interaction, id_loja: int, preco: int):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Você não é o proprietário desta loja."),
                ephemeral=True
            )
            return

        if preco <= 0:
            await interaction.response.send_message(
                embed=error_embed("Preço Inválido", "O preço de venda deve ser maior que zero."),
                ephemeral=True
            )
            return

        await db.set_shop_sale_status(id_loja, is_for_sale=1, price=preco)

        embed = success_embed(
            "Comércio Anunciado para Venda!",
            f"🏪 **Estabelecimento:** **{shop['name']}**\n"
            f"🏷️ **Preço Anunciado:** `{preco:,} moedas`\n"
            f"📢 A loja agora está visível no `/painel_imoveis` para qualquer comprador interessado!"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_retirar_venda",
        description="Cancela o anúncio de venda da sua loja no mercado de imóveis."
    )
    @app_commands.describe(id_loja="ID do seu comércio")
    async def loja_retirar_venda(self, interaction: discord.Interaction, id_loja: int):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Você não é o proprietário desta loja."),
                ephemeral=True
            )
            return

        await db.set_shop_sale_status(id_loja, is_for_sale=0)
        await interaction.response.send_message(
            embed=success_embed("Anúncio Cancelado", f"**{shop['name']}** não está mais à venda no mercado."),
            ephemeral=True
        )

    # ----------------------------------------------------
    # GESTÃO DA LOJA & PAINEL DO PROPRIETÁRIO
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_loja",
        description="Exibe o painel de gestão do seu comércio com saldo, funcionários e atalhos."
    )
    @app_commands.describe(id_loja="ID da loja que você deseja gerenciar")
    async def painel_loja(self, interaction: discord.Interaction, id_loja: int):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja Inexistente", "Não foi encontrada nenhuma loja com esse ID."),
                ephemeral=True
            )
            return

        employees = await db.get_shop_employees(id_loja)
        transactions = await db.get_shop_transactions(id_loja, limit=4)

        owner_text = f"<@{shop['owner_id']}>" if shop["owner_id"] else "👑 *Propriedade do Reino*"
        sale_badge = f"🏷️ **À Venda por:** `{shop['sale_price']:,} moedas`" if shop["is_for_sale"] else "🔒 **Não está à venda**"

        embed = clan_embed(
            f"🏪 Painel Comercial: {shop['name']} (ID: #{shop['shop_id']})",
            f"Gestão de finanças, estoque e equipe de trabalhadores do estabelecimento.\n\n"
            f"👑 **Proprietário:** {owner_text}\n"
            f"🏷️ **Ramo / Categoria:** `{shop['category']}`\n"
            f"💰 **Saldo em Caixa:** `{shop['balance']:,} moedas`\n"
            f"⭐ **Nível da Loja:** `Nível {shop['level']}`\n"
            f"📊 **Status:** {sale_badge}\n"
            f"───────────────────────────"
        )

        # Quadro de Funcionários
        if employees:
            emp_lines = [
                f"• <@{e['user_id']}> — **{e['job_title']}** (Salário: `{e['salary']:,}` | Turnos: `{e['total_shifts']}`)"
                for e in employees
            ]
            embed.add_field(name=f"👥 Equipe de Funcionários ({len(employees)})", value="\n".join(emp_lines), inline=False)
        else:
            embed.add_field(
                name="👥 Equipe de Funcionários (0)",
                value="*Nenhum trabalhador contratado. Use `/loja_contratar` para recrutar membros.*",
                inline=False
            )

        # Últimas Movimentações Financeiras
        if transactions:
            t_lines = []
            for t in transactions:
                sinal = "+" if t["type"] in ("deposit", "sale_revenue") else "-"
                icon = "🟢" if t["type"] in ("deposit", "sale_revenue") else "🔴"
                data = str(t["created_at"])[:10]
                t_lines.append(f"{icon} `{sinal}{t['amount']:,}` — *{t['description']}* ({data})")
            embed.add_field(name="📜 Últimas Movimentações do Caixa", value="\n".join(t_lines), inline=False)

        embed.set_footer(text="Riften Comércios • Use os botões abaixo para movimentar o caixa")
        await interaction.response.send_message(embed=embed, view=ShopManagementView())

    # ----------------------------------------------------
    # GESTÃO DE TRABALHADORES REAIS (CONTRATAÇÃO / FOLHA)
    # ----------------------------------------------------
    @app_commands.command(
        name="loja_contratar",
        description="Contrata um membro real do servidor para trabalhar no seu comércio."
    )
    @app_commands.describe(
        id_loja="ID do seu comércio",
        trabalhador="Membro a ser contratado",
        cargo="Função do trabalhador (ex: Mestre Forjador, Balconista, Aprendiz, Alquimista)",
        salario="Salário acordado por turno/pagamento em moedas"
    )
    async def loja_contratar(
        self,
        interaction: discord.Interaction,
        id_loja: int,
        trabalhador: discord.Member,
        cargo: str,
        salario: int = 0
    ):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas o proprietário do comércio pode contratar funcionários."),
                ephemeral=True
            )
            return

        if trabalhador.bot:
            await interaction.response.send_message(
                embed=error_embed("Inválido", "Você não pode contratar bots! Apenas trabalhadores reais do servidor."),
                ephemeral=True
            )
            return

        existing = await db.get_employee(id_loja, trabalhador.id)
        if existing:
            await interaction.response.send_message(
                embed=warning_embed(
                    "Já Contratado",
                    f"{trabalhador.mention} já faz parte da equipe de **{shop['name']}** como `{existing['job_title']}`."
                ),
                ephemeral=True
            )
            return

        await db.hire_employee(
            shop_id=id_loja,
            guild_id=interaction.guild_id,
            user_id=trabalhador.id,
            job_title=cargo.strip(),
            salary=max(0, salario)
        )

        embed = success_embed(
            "Novo Contrato de Trabalho Assinado!",
            f"🤝 **Comércio:** **{shop['name']}**\n"
            f"👷 **Trabalhador:** {trabalhador.mention}\n"
            f"🏷️ **Função / Cargo:** `{cargo.strip()}`\n"
            f"💰 **Salário Acordado:** `{salario:,} moedas/turno`\n\n"
            f"📢 *O trabalhador já pode utilizar `/loja_bater_ponto` para registrar seus serviços.*"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_demitir",
        description="Encerra o contrato de trabalho de um funcionário da sua loja."
    )
    @app_commands.describe(
        id_loja="ID do seu comércio",
        trabalhador="Funcionário a ser desligado"
    )
    async def loja_demitir(self, interaction: discord.Interaction, id_loja: int, trabalhador: discord.Member):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas o proprietário pode demitir funcionários."),
                ephemeral=True
            )
            return

        emp = await db.get_employee(id_loja, trabalhador.id)
        if not emp:
            await interaction.response.send_message(
                embed=error_embed("Não Encontrado", f"{trabalhador.mention} não trabalha nesta loja."),
                ephemeral=True
            )
            return

        await db.fire_employee(id_loja, trabalhador.id)

        embed = success_embed(
            "Contrato de Trabalho Encerrado",
            f"❌ O membro {trabalhador.mention} foi desligado da equipe de **{shop['name']}**."
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_pagar_funcionario",
        description="Paga o salário de um trabalhador utilizando o saldo do caixa da sua loja."
    )
    @app_commands.describe(
        id_loja="ID do seu comércio",
        trabalhador="Funcionário a ser pago",
        valor="Quantidade de moedas a pagar",
        motivo="Motivo ou descrição do pagamento"
    )
    async def loja_pagar_funcionario(
        self,
        interaction: discord.Interaction,
        id_loja: int,
        trabalhador: discord.Member,
        valor: int,
        motivo: str = "Salário / Soldo Comercial"
    ):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas o proprietário pode emitir pagamentos da loja."),
                ephemeral=True
            )
            return

        if valor <= 0:
            await interaction.response.send_message(
                embed=error_embed("Valor Inválido", "O valor precisa ser maior que zero."),
                ephemeral=True
            )
            return

        emp = await db.get_employee(id_loja, trabalhador.id)
        if not emp:
            await interaction.response.send_message(
                embed=error_embed("Não é Funcionário", f"{trabalhador.mention} não está registrado na equipe da loja."),
                ephemeral=True
            )
            return

        sucesso = await db.pay_shop_employee(
            shop_id=id_loja,
            guild_id=interaction.guild_id,
            user_id=trabalhador.id,
            amount=valor,
            paid_by=interaction.user.id,
            reason=motivo.strip()
        )

        if not sucesso:
            await interaction.response.send_message(
                embed=error_embed(
                    "Saldo Insuficiente no Caixa",
                    f"O caixa de **{shop['name']}** tem apenas `{shop['balance']:,} moedas`, insuficiente para pagar `{valor:,} moedas`.\n"
                    f"Deposite mais moedas no caixa usando `/loja_depositar`."
                ),
                ephemeral=True
            )
            return

        embed = success_embed(
            "Salário Pago com Sucesso!",
            f"💵 **Trabalhador:** {trabalhador.mention} (`{emp['job_title']}`)\n"
            f"🏪 **Comércio:** **{shop['name']}**\n"
            f"💰 **Valor Pago:** `{valor:,} moedas` (debitado do caixa da loja)\n"
            f"📝 **Motivo:** *{motivo.strip()}*\n"
            f"📊 **Saldo Restante da Loja:** `{shop['balance'] - valor:,} moedas`"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="loja_pagar_folha",
        description="Paga o salário de TODOS os funcionários ativos da sua loja de uma só vez."
    )
    @app_commands.describe(
        id_loja="ID do seu comércio",
        motivo="Descrição do pagamento em lote"
    )
    async def loja_pagar_folha(self, interaction: discord.Interaction, id_loja: int, motivo: str = "Folha Salarial Regular"):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        if shop["owner_id"] != interaction.user.id and not interaction.user.guild_permissions.administrator:
            await interaction.response.send_message(
                embed=error_embed("Acesso Negado", "Apenas o proprietário pode executar a folha de pagamento."),
                ephemeral=True
            )
            return

        employees = await db.get_shop_employees(id_loja)
        if not employees:
            await interaction.response.send_message(
                embed=warning_embed("Sem Funcionários", "Não há trabalhadores ativos cadastrados nesta loja."),
                ephemeral=True
            )
            return

        total_folha = sum(e["salary"] for e in employees)
        if total_folha == 0:
            await interaction.response.send_message(
                embed=warning_embed("Salários Zerados", "Os funcionários cadastrados possuem salário definido como 0 moedas."),
                ephemeral=True
            )
            return

        if shop["balance"] < total_folha:
            await interaction.response.send_message(
                embed=error_embed(
                    "Saldo Insuficiente no Caixa",
                    f"O custo total da folha é de `{total_folha:,} moedas`, mas o caixa possui apenas `{shop['balance']:,} moedas`.\n"
                    f"Adicione mais fundos com `/loja_depositar` antes de rodar a folha."
                ),
                ephemeral=True
            )
            return

        # Efetua os pagamentos individuais
        for e in employees:
            if e["salary"] > 0:
                await db.pay_shop_employee(
                    shop_id=id_loja,
                    guild_id=interaction.guild_id,
                    user_id=e["user_id"],
                    amount=e["salary"],
                    paid_by=interaction.user.id,
                    reason=motivo.strip()
                )

        embed = success_embed(
            "Folha Salarial da Equipe Concluída!",
            f"🏪 **Comércio:** **{shop['name']}**\n"
            f"👥 **Total de Funcionários Pagos:** `{len(employees)}`\n"
            f"💰 **Total Desembolsado do Caixa:** `{total_folha:,} moedas`\n"
            f"📊 **Novo Saldo em Caixa:** `{shop['balance'] - total_folha:,} moedas`\n"
            f"📝 **Motivo:** *{motivo.strip()}*"
        )
        await interaction.response.send_message(embed=embed)

    # ----------------------------------------------------
    # COMANDOS PARA OS TRABALHADORES REAIS
    # ----------------------------------------------------
    @app_commands.command(
        name="loja_bater_ponto",
        description="[Trabalhador] Registra um turno de serviço, confecção de itens ou atendimento em uma loja."
    )
    @app_commands.describe(
        id_loja="ID da loja onde você trabalha",
        tipo_trabalho="Atividade realizada (ex: Forja de Espadas, Atendimento, Coleta)",
        relatorio="Detalhes do que foi produzido ou feito durante o turno"
    )
    async def loja_bater_ponto(
        self,
        interaction: discord.Interaction,
        id_loja: int,
        tipo_trabalho: str,
        relatorio: str
    ):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja Inexistente", "ID de comércio inválido."),
                ephemeral=True
            )
            return

        emp = await db.get_employee(id_loja, interaction.user.id)
        if not emp:
            await interaction.response.send_message(
                embed=error_embed(
                    "Sem Vínculo Empregatício",
                    f"Você não é funcionário registrado de **{shop['name']}**."
                ),
                ephemeral=True
            )
            return

        await db.log_shop_work(
            shop_id=id_loja,
            guild_id=interaction.guild_id,
            user_id=interaction.user.id,
            work_type=tipo_trabalho.strip(),
            notes=relatorio.strip()
        )

        embed = success_embed(
            "Ponto Batido com Sucesso!",
            f"⚒️ **Trabalhador:** {interaction.user.mention} (`{emp['job_title']}`)\n"
            f"🏪 **Comércio:** **{shop['name']}**\n"
            f"📋 **Atividade:** {tipo_trabalho.strip()}\n"
            f"📝 **Relatório:** *{relatorio.strip()}*\n"
            f"📈 **Total de Jornadas Computadas:** `{emp['total_shifts'] + 1}`"
        )
        await interaction.response.send_message(embed=embed)

    @app_commands.command(
        name="meus_empregos",
        description="Exibe todos os seus contratos de trabalho, cargos, salários e turnos realizados."
    )
    async def meus_empregos(self, interaction: discord.Interaction):
        jobs = await db.get_user_employments(interaction.guild_id, interaction.user.id)
        if not jobs:
            await interaction.response.send_message(
                embed=warning_embed(
                    "Nenhum Emprego Ativo",
                    "Você não está empregado em nenhum comércio de Riften no momento. Procure um comerciante com `/painel_imoveis`!"
                ),
                ephemeral=True
            )
            return

        embed = clan_embed(
            f"💼 Carteira de Trabalho de {interaction.user.display_name}",
            "Aqui estão os seus vínculos empregatícios ativos no reino:"
        )

        for j in jobs:
            embed.add_field(
                name=f"🏪 {j['shop_name']} ({j['shop_category']})",
                value=(
                    f"🏷️ **Cargo:** `{j['job_title']}`\n"
                    f"💰 **Salário:** `{j['salary']:,} moedas/turno`\n"
                    f"⏱️ **Jornadas Concluídas:** `{j['total_shifts']}`\n"
                    f"💵 **Total Já Recebido:** `{j['total_earned']:,} moedas`\n"
                    f"👑 **Patrão / Dono:** <@{j['owner_id'] if j['owner_id'] else 'Reino'}>"
                ),
                inline=False
            )

        await interaction.response.send_message(embed=embed, ephemeral=True)

    @app_commands.command(
        name="loja_trabalhadores",
        description="Lista todos os funcionários e a equipe contratada de uma loja."
    )
    @app_commands.describe(id_loja="ID do comércio")
    async def loja_trabalhadores(self, interaction: discord.Interaction, id_loja: int):
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            await interaction.response.send_message(
                embed=error_embed("Loja não encontrada", "ID inválido."),
                ephemeral=True
            )
            return

        employees = await db.get_shop_employees(id_loja)
        if not employees:
            await interaction.response.send_message(
                embed=warning_embed("Sem Equipe", f"A loja **{shop['name']}** ainda não contratou nenhum trabalhador."),
                ephemeral=True
            )
            return

        embed = clan_embed(
            f"👥 Equipe de Trabalhadores — {shop['name']}",
            f"Relação de funcionários registrados no comércio (ID: `#{id_loja}`):"
        )

        for e in employees:
            embed.add_field(
                name=f"👷 <@{e['user_id']}> — {e['job_title']}",
                value=(
                    f"💰 **Salário:** `{e['salary']:,} moedas`\n"
                    f"⏱️ **Turnos Concluídos:** `{e['total_shifts']}`\n"
                    f"💵 **Ganhos Acumulados:** `{e['total_earned']:,} moedas`"
                ),
                inline=True
            )

        await interaction.response.send_message(embed=embed)


async def setup(bot: commands.Bot):
    await bot.add_cog(ShopsCog(bot))
