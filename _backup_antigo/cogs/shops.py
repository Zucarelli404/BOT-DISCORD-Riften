"""
Cog de Comércios, Estabelecimentos de Clãs e Mural de Pedidos/Encomendas para Produtores & Coletores de Riften.
- Gestão de Estabelecimentos Comerciais e Oficinas vinculadas aos Clãs/Casas Nobres.
- Quadro de Trabalhadores & Funcionários das Lojas.
- Mural Central de Pedidos & Encomendas para Produtores e Coletores.
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import Optional, List, Dict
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
    "🌾 Moinho & Fazenda Nobre",
    "⛏️ Mina & Pedreira",
    "🏹 Arqueria & Caça",
    "🏛️ Outros Ofícios Nobres"
]


# ==============================================================================
# MODAIS: MURAL DE PEDIDOS & ENCOMENDAS
# ==============================================================================
class CreateMarketOrderModal(discord.ui.Modal, title="Criar Pedido / Encomenda no Mural"):
    item_title = discord.ui.TextInput(
        label="Item / Material Desejado",
        placeholder="Ex: 50 Troncos de Carvalho, 10 Poções de Cura, 5 Armaduras...",
        min_length=3,
        max_length=80,
        required=True
    )
    category = discord.ui.TextInput(
        label="Tipo (Coleta ou Artesanato)",
        placeholder="Digite: Coleta ou Artesanato",
        min_length=3,
        max_length=20,
        required=True
    )
    reward = discord.ui.TextInput(
        label="Recompensa Oferecida",
        placeholder="Ex: 500 moedas, Troca por trigo, Pagamento na entrega...",
        max_length=80,
        required=True
    )
    deadline_and_details = discord.ui.TextInput(
        label="Prazo & Detalhes da Encomenda",
        style=discord.TextStyle.paragraph,
        placeholder="Informe o prazo estimado, local de entrega ou instruções para o coletor/produtor...",
        max_length=500,
        required=False
    )

    async def on_submit(self, interaction: discord.Interaction):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        guild = interaction.guild
        member = interaction.user
        title_val = self.item_title.value.strip()
        cat_val = self.category.value.strip().capitalize()
        if "coleta" in cat_val.lower():
            cat_clean = "Coleta"
            cat_emoji = "🌿"
        else:
            cat_clean = "Artesanato"
            cat_emoji = "🔨"

        reward_val = self.reward.value.strip()
        details_val = self.deadline_and_details.value.strip()

        # Salva o pedido no SQLite
        order_id = await db.create_market_order(
            guild_id=guild.id,
            requester_id=member.id,
            item_title=title_val,
            category=cat_clean,
            reward=reward_val,
            details=details_val,
            channel_id=interaction.channel_id
        )

        user_clan = await db.get_user_clan(guild.id, member.id)
        clan_tag = f"[{user_clan['tag']}] " if user_clan and user_clan.get("tag") else ""
        clan_name = f" (Casa {clan_tag}{user_clan['name']})" if user_clan else ""

        order_embed = clan_embed(
            f"📦 Encomenda #{order_id} — {title_val}",
            f"Novo pedido de trabalho publicado no **Mural de Riften**!\n───────────────────────────"
        )
        order_embed.add_field(name="👤 Solicitante", value=f"{member.mention}{clan_name}", inline=True)
        order_embed.add_field(name=f"{cat_emoji} Categoria", value=f"`{cat_clean}`", inline=True)
        order_embed.add_field(name="💰 Recompensa", value=f"**{reward_val}**", inline=True)
        if details_val:
            order_embed.add_field(name="📝 Detalhes & Instruções", value=f"*{details_val}*", inline=False)
        order_embed.add_field(name="⏳ Status", value="🟢 **Aberto para Coleta / Produção**", inline=False)

        if member.display_avatar:
            order_embed.set_thumbnail(url=member.display_avatar.url)
        order_embed.set_footer(text=f"Pedido #{order_id} • Produtores/Coletores cliquem em 'Aceitar Encomenda'")

        view = OrderActionView(order_id=order_id, requester_id=member.id)
        msg = await interaction.channel.send(embed=order_embed, view=view)
        await db.set_order_message_info(order_id, interaction.channel_id, msg.id)

        await interaction.followup.send(
            embed=success_embed("Encomenda Publicada!", f"Seu pedido **#{order_id}** foi afixado no mural de {interaction.channel.mention}."),
            ephemeral=True
        )


# ==============================================================================
# VIEWS INTERATIVAS DO MURAL DE PEDIDOS
# ==============================================================================
class OrderActionView(discord.ui.View):
    """View afixada em cada mensagem de Encomenda no Mural."""
    def __init__(self, order_id: int, requester_id: int):
        super().__init__(timeout=None)
        self.order_id = order_id
        self.requester_id = requester_id

    @discord.ui.button(
        label="Aceitar Encomenda",
        style=discord.ButtonStyle.success,
        emoji="✋",
        custom_id="order_btn:claim"
    )
    async def claim_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer()
            except discord.HTTPException:
                pass

        # Extrai order_id do embed se não estiver setado
        msg = interaction.message
        order_id = self.order_id
        if not order_id and msg and msg.embeds:
            for part in msg.embeds[0].title.split("#"):
                digits = "".join(filter(str.isdigit, part.split()[0] if part else ""))
                if digits:
                    order_id = int(digits)
                    break

        order = await db.get_market_order(order_id)
        if not order:
            return await interaction.followup.send(embed=error_embed("Não Encontrado", "Pedido não localizado."), ephemeral=True)

        if order["status"] != "open":
            claimed_user = f"<@{order['claimed_by']}>" if order.get("claimed_by") else "outro membro"
            return await interaction.followup.send(
                embed=warning_embed("Indisponível", f"Esta encomenda já foi aceita por {claimed_user}."),
                ephemeral=True
            )

        if order["requester_id"] == interaction.user.id:
            return await interaction.followup.send(
                embed=error_embed("Inválido", "Você não pode aceitar seu próprio pedido."),
                ephemeral=True
            )

        await db.claim_market_order(order_id, interaction.user.id)

        # Atualiza embed da mensagem
        if msg and msg.embeds:
            embed = msg.embeds[0]
            for i, field in enumerate(embed.fields):
                if "Status" in field.name:
                    embed.set_field_at(i, name="⏳ Status", value=f"🟡 **Em Produção por {interaction.user.mention}**", inline=False)
                    break
            button.disabled = True
            await msg.edit(embed=embed, view=self)

        resp = success_embed(
            "Encomenda Aceita! ⚒️",
            f"Você assumiu o pedido **#{order_id}** (`{order['item_title']}`).\n"
            f"👤 **Solicitante:** <@{order['requester_id']}>\n"
            f"💰 **Recompensa:** `{order['reward']}`\n\n"
            f"📦 *Assim que coletar/produzir, combine a entrega com o solicitante e clique em **Marcar como Entregue**!*"
        )
        await interaction.followup.send(embed=resp, ephemeral=True)

    @discord.ui.button(
        label="Marcar como Entregue",
        style=discord.ButtonStyle.primary,
        emoji="✅",
        custom_id="order_btn:complete"
    )
    async def complete_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer()
            except discord.HTTPException:
                pass

        msg = interaction.message
        order_id = self.order_id
        if not order_id and msg and msg.embeds:
            for part in msg.embeds[0].title.split("#"):
                digits = "".join(filter(str.isdigit, part.split()[0] if part else ""))
                if digits:
                    order_id = int(digits)
                    break

        order = await db.get_market_order(order_id)
        if not order:
            return await interaction.followup.send(embed=error_embed("Não Encontrado", "Pedido não localizado."), ephemeral=True)

        # Permissão: solicitante, quem aceitou ou admin
        can_complete = (
            interaction.user.id == order["requester_id"]
            or interaction.user.id == order.get("claimed_by")
            or interaction.user.guild_permissions.administrator
        )
        if not can_complete:
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas o solicitante ou quem aceitou a encomenda pode finalizá-la."),
                ephemeral=True
            )

        await db.complete_market_order(order_id)

        if msg and msg.embeds:
            embed = msg.embeds[0]
            for i, field in enumerate(embed.fields):
                if "Status" in field.name:
                    embed.set_field_at(i, name="⏳ Status", value=f"✅ **Entregue & Concluído por <@{order.get('claimed_by', interaction.user.id)}>**", inline=False)
                    break
            for child in self.children:
                child.disabled = True
            await msg.edit(embed=embed, view=self)

        await interaction.followup.send(
            embed=success_embed("Encomenda Concluída!", f"O pedido **#{order_id}** foi marcado como entregue com sucesso!"),
            ephemeral=True
        )

    @discord.ui.button(
        label="Cancelar",
        style=discord.ButtonStyle.secondary,
        emoji="❌",
        custom_id="order_btn:cancel"
    )
    async def cancel_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer()
            except discord.HTTPException:
                pass

        msg = interaction.message
        order_id = self.order_id
        if not order_id and msg and msg.embeds:
            for part in msg.embeds[0].title.split("#"):
                digits = "".join(filter(str.isdigit, part.split()[0] if part else ""))
                if digits:
                    order_id = int(digits)
                    break

        order = await db.get_market_order(order_id)
        if not order:
            return await interaction.followup.send(embed=error_embed("Não Encontrado", "Pedido não localizado."), ephemeral=True)

        if interaction.user.id != order["requester_id"] and not interaction.user.guild_permissions.administrator:
            return await interaction.followup.send(
                embed=error_embed("Acesso Negado", "Apenas quem criou o pedido pode cancelá-lo."),
                ephemeral=True
            )

        await db.cancel_market_order(order_id)

        if msg and msg.embeds:
            embed = msg.embeds[0]
            for i, field in enumerate(embed.fields):
                if "Status" in field.name:
                    embed.set_field_at(i, name="⏳ Status", value="❌ **Pedido Cancelado pelo Solicitante**", inline=False)
                    break
            for child in self.children:
                child.disabled = True
            await msg.edit(embed=embed, view=self)

        await interaction.followup.send(
            embed=warning_embed("Pedido Cancelado", f"O pedido **#{order_id}** foi cancelado e encerrado."),
            ephemeral=True
        )


class MarketBoardView(discord.ui.View):
    """View persistente do Painel Central do Mural de Encomendas."""
    def __init__(self):
        super().__init__(timeout=None)

    @discord.ui.button(
        label="Criar Pedido / Encomenda",
        style=discord.ButtonStyle.success,
        emoji="📦",
        custom_id="market_board:create_order"
    )
    async def create_order_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.send_modal(CreateMarketOrderModal())
            except discord.HTTPException:
                pass

    @discord.ui.button(
        label="Ver Pedidos Abertos",
        style=discord.ButtonStyle.primary,
        emoji="📜",
        custom_id="market_board:list_open"
    )
    async def list_open_btn(self, interaction: discord.Interaction, button: discord.ui.Button):
        if not interaction.response.is_done():
            try:
                await interaction.response.defer(ephemeral=True)
            except discord.HTTPException:
                pass

        orders = await db.get_open_market_orders(interaction.guild_id, limit=10)
        if not orders:
            return await interaction.followup.send(
                embed=clan_embed(
                    "📦 Mural de Encomendas — Riften",
                    "Nenhum pedido de coleta ou artesanato aberto no momento!\n\n"
                    "👉 *Clique no botão **📦 Criar Pedido / Encomenda** para solicitar materiais.*"
                ),
                ephemeral=True
            )

        embed = clan_embed(
            "📜 Encomendas & Pedidos Abertos no Mural",
            "Abaixo estão os pedidos aguardando produtores e coletores:\n───────────────────────────"
        )

        for o in orders:
            status_txt = "🟢 *Aberto*" if o["status"] == "open" else f"🟡 *Em Produção por <@{o['claimed_by']}>*"
            cat_emoji = "🌿" if o["category"] == "Coleta" else "🔨"
            embed.add_field(
                name=f"📦 #{o['order_id']} — {o['item_title']}",
                value=(
                    f"👤 **Solicitante:** <@{o['requester_id']}>\n"
                    f"{cat_emoji} **Tipo:** `{o['category']}`\n"
                    f"💰 **Recompensa:** **{o['reward']}**\n"
                    f"📊 **Status:** {status_txt}\n"
                    f"📝 *{o['details'] or 'Sem instruções adicionais'}*"
                ),
                inline=False
            )

        embed.set_footer(text="Coletores & Artesãos: Aceitem os pedidos diretamente no mural!")
        await interaction.followup.send(embed=embed, ephemeral=True)


# ==============================================================================
# COG PRINCIPAL DE COMÉRCIO & MURAL DE PEDIDOS
# ==============================================================================
class ShopsCog(commands.Cog, name="Comércio & Encomendas"):
    """Módulo de Estabelecimentos das Casas Nobres e Mural de Encomendas para Produtores."""

    def __init__(self, bot: commands.Bot):
        self.bot = bot

    # ----------------------------------------------------
    # MURAL DE PEDIDOS & ENCOMENDAS
    # ----------------------------------------------------
    @app_commands.command(
        name="painel_mural_pedidos",
        description="Publica o Mural Central de Pedidos e Encomendas para Produtores e Coletores."
    )
    @app_commands.describe(
        titulo="Título do Mural de Encomendas",
        descricao="Instruções para solicitantes e artesãos"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def painel_mural_pedidos(
        self,
        interaction: discord.Interaction,
        titulo: str = "Mural de Encomendas & Pedidos de Riften",
        descricao: str = (
            "Seja bem-vindo(a) ao **Mural de Encomendas da Cidade de Riften**!\n\n"
            "📦 **Para Cidadãos, Casas Nobres & Guardas:**\n"
            "Precisa de minérios, madeiras nobres, armas ou poções? Clique no botão **`📦 Criar Pedido / Encomenda`** para afixar sua solicitação no mural com a recompensa combinada!\n\n"
            "🌿🔨 **Para Produtores & Coletores:**\n"
            "Consulte os pedidos em aberto e clique em **`✋ Aceitar Encomenda`** para pegar o trabalho e faturar no feudo!\n\n"
            "👇 *Utilize os botões abaixo para criar uma encomenda ou consultar os pedidos abertos:*"
        )
    ):
        await interaction.response.defer(ephemeral=True)

        embed = clan_embed(f"📜 {titulo}", descricao)
        embed.set_thumbnail(url="https://cdn-icons-png.flaticon.com/512/3081/3081840.png")
        if interaction.guild.icon:
            embed.set_footer(text=f"{interaction.guild.name} • Mural Oficial de Produção", icon_url=interaction.guild.icon.url)

        view = MarketBoardView()
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(
            embed=success_embed("Mural Publicado!", f"O Mural de Pedidos foi afixado em {interaction.channel.mention}."),
            ephemeral=True
        )

    @app_commands.command(
        name="pedidos_abertos",
        description="Lista todos os pedidos de coleta e artesanato em aberto no Mural de Riften."
    )
    async def pedidos_abertos(self, interaction: discord.Interaction):
        await interaction.response.defer()

        orders = await db.get_open_market_orders(interaction.guild_id, limit=15)
        if not orders:
            return await interaction.followup.send(
                embed=clan_embed(
                    "📦 Mural de Encomendas — Riften",
                    "Nenhum pedido de coleta ou artesanato aberto no momento!\n"
                    "Use `/pedido_criar` ou use o botão no painel do mural para solicitar matérias-primas."
                )
            )

        embed = clan_embed(
            "📜 Encomendas & Pedidos Abertos no Mural",
            "Trabalhos disponíveis para artesãos e coletores de Riften:\n───────────────────────────"
        )

        for o in orders:
            status_txt = "🟢 *Aberto*" if o["status"] == "open" else f"🟡 *Em Produção por <@{o['claimed_by']}>*"
            cat_emoji = "🌿" if o["category"] == "Coleta" else "🔨"
            embed.add_field(
                name=f"📦 #{o['order_id']} — {o['item_title']}",
                value=(
                    f"👤 **Solicitante:** <@{o['requester_id']}>\n"
                    f"{cat_emoji} **Tipo:** `{o['category']}`\n"
                    f"💰 **Recompensa:** **{o['reward']}**\n"
                    f"📊 **Status:** {status_txt}\n"
                    f"📝 *{o['details'] or 'Sem instruções adicionais'}*"
                ),
                inline=False
            )

        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # ESTABELECIMENTOS COMERCIAIS DAS CASAS NOBRES
    # ----------------------------------------------------
    @app_commands.command(
        name="cla_lojas",
        description="Exibe todos os estabelecimentos comerciais e oficinas pertencentes a uma Casa Nobre."
    )
    @app_commands.describe(nome_cla="Nome da Casa Nobre (deixe vazio para ver da sua própria Casa)")
    async def cla_lojas(self, interaction: discord.Interaction, nome_cla: Optional[str] = None):
        await interaction.response.defer()

        if nome_cla:
            clan = await db.get_clan_by_name(interaction.guild_id, nome_cla.strip())
            if not clan:
                return await interaction.followup.send(
                    embed=error_embed("Casa Não Encontrada", f"Nenhuma Casa com o nome **{nome_cla}** foi encontrada.")
                )
        else:
            user_clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
            if not user_clan:
                return await interaction.followup.send(
                    embed=warning_embed("Sem Casa Nobre", "Você não pertence a uma Casa Nobre. Informe o nome de uma Casa para consultar.")
                )
            clan = user_clan

        shops = await db.get_clan_shops(clan["clan_id"], interaction.guild_id)
        if not shops:
            embed = clan_embed(
                f"🏰 Domínios Comerciais — Casa {clan['name']}",
                f"A Casa Nobre **{clan['name']}** ainda não possui estabelecimentos comerciais registrados.\n"
                f"Use `/loja_criar` (Admin) para cadastrar forjas, tavernas e oficinas para a Casa!"
            )
            return await interaction.followup.send(embed=embed)

        embed = clan_embed(
            f"🏰 Domínios Comerciais & Oficinas — Casa {clan['name']}",
            f"Relação de estabelecimentos operados pelos membros da Casa:\n───────────────────────────"
        )

        for s in shops:
            employees = await db.get_shop_employees(s["shop_id"])
            emp_count = len(employees)
            embed.add_field(
                name=f"🏪 #{s['shop_id']} — {s['name']}",
                value=(
                    f"🏷️ **Ramo / Especialidade:** `{s['category']}`\n"
                    f"👥 **Trabalhadores Ativos:** `{emp_count}` funcionários\n"
                    f"📝 *{s['description'] or 'Sem descrição cadastrada.'}*"
                ),
                inline=False
            )

        embed.set_footer(text="Líderes: Usem /cla_loja_contratar para alocar trabalhadores na loja")
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="cla_loja_contratar",
        description="Aloca um cidadão ou artesão para trabalhar em um comércio da sua Casa Nobre."
    )
    @app_commands.describe(
        id_loja="ID do estabelecimento comercial da Casa",
        trabalhador="Membro a ser alocado",
        cargo="Função (ex: Mestre Forjador, Alquimista Chefe, Balconista, Mineiro Chefe)"
    )
    async def cla_loja_contratar(
        self,
        interaction: discord.Interaction,
        id_loja: int,
        trabalhador: discord.Member,
        cargo: str
    ):
        await interaction.response.defer()
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            return await interaction.followup.send(embed=error_embed("Loja Inexistente", "ID inválido."))

        user_clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not user_clan or user_clan["clan_id"] != shop.get("clan_id"):
            if not interaction.user.guild_permissions.administrator:
                return await interaction.followup.send(
                    embed=error_embed("Acesso Negado", "Apenas membros da Casa Nobre dona podem alocar funcionários nesta loja.")
                )

        if trabalhador.bot:
            return await interaction.followup.send(embed=error_embed("Inválido", "Você não pode alocar bots como trabalhadores!"))

        existing = await db.get_employee(id_loja, trabalhador.id)
        if existing:
            return await interaction.followup.send(
                embed=warning_embed("Já Alocado", f"{trabalhador.mention} já trabalha em **{shop['name']}** como `{existing['job_title']}`.")
            )

        await db.hire_employee(
            shop_id=id_loja,
            guild_id=interaction.guild_id,
            user_id=trabalhador.id,
            job_title=cargo.strip(),
            salary=0
        )

        embed = success_embed(
            "Trabalhador Alocado com Sucesso! 🤝",
            f"👤 **Trabalhador:** {trabalhador.mention}\n"
            f"🏪 **Estabelecimento:** **{shop['name']}** (Casa `{shop.get('clan_name', 'Nobre')}`)\n"
            f"🔨 **Função Designada:** `{cargo.strip()}`"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="cla_loja_demitir",
        description="Remove um trabalhador do estabelecimento da sua Casa Nobre."
    )
    @app_commands.describe(
        id_loja="ID do comércio da Casa",
        trabalhador="Membro a ser removido"
    )
    async def cla_loja_demitir(self, interaction: discord.Interaction, id_loja: int, trabalhador: discord.Member):
        await interaction.response.defer()
        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            return await interaction.followup.send(embed=error_embed("Loja Inexistente", "ID inválido."))

        user_clan = await db.get_user_clan(interaction.guild_id, interaction.user.id)
        if not user_clan or user_clan["clan_id"] != shop.get("clan_id"):
            if not interaction.user.guild_permissions.administrator:
                return await interaction.followup.send(
                    embed=error_embed("Acesso Negado", "Você não tem autoridade sobre este estabelecimento.")
                )

        emp = await db.get_employee(id_loja, trabalhador.id)
        if not emp:
            return await interaction.followup.send(
                embed=error_embed("Não Encontrado", f"{trabalhador.mention} não está registrado nesta loja.")
            )

        await db.fire_employee(id_loja, trabalhador.id)
        embed = success_embed(
            "Trabalhador Desligado",
            f"👤 {trabalhador.mention} foi removido da equipe de **{shop['name']}**."
        )
        await interaction.followup.send(embed=embed)

    # ----------------------------------------------------
    # COMANDOS ADMINISTRATIVOS DA STAFF
    # ----------------------------------------------------
    @app_commands.command(
        name="loja_criar",
        description="[Admin] Cria um novo estabelecimento comercial na cidade e vincula a uma Casa Nobre."
    )
    @app_commands.describe(
        nome="Nome do estabelecimento comercial ou oficina",
        categoria="Ramo (ex: Ferraria, Alquimia, Taverna, Armazém, Carpintaria)",
        descricao="História, especialidade ou localização",
        nome_cla_dono="Nome da Casa Nobre dona do estabelecimento"
    )
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_criar(
        self,
        interaction: discord.Interaction,
        nome: str,
        categoria: str,
        descricao: str = "",
        nome_cla_dono: Optional[str] = None
    ):
        await interaction.response.defer()

        clan_id = None
        if nome_cla_dono:
            clan = await db.get_clan_by_name(interaction.guild_id, nome_cla_dono.strip())
            if clan:
                clan_id = clan["clan_id"]

        shop_id = await db.create_shop(
            guild_id=interaction.guild_id,
            name=nome.strip(),
            category=categoria.strip(),
            description=descricao.strip(),
            sale_price=0,
            owner_id=None,
            is_for_sale=0,
            clan_id=clan_id
        )

        owner_txt = f"Casa Nobre **{nome_cla_dono}**" if clan_id else "👑 *Propriedade Real de Riften*"
        embed = success_embed(
            "Estabelecimento Comercial Criado com Sucesso!",
            f"🏪 **Comércio:** **{nome.strip()}** (ID: `#{shop_id}`)\n"
            f"🏷️ **Ramo:** `{categoria.strip()}`\n"
            f"👑 **Proprietário:** {owner_txt}\n"
            f"📝 **Descrição:** {descricao.strip() or '*Nenhuma descrição informada.*'}"
        )
        await interaction.followup.send(embed=embed)

    @app_commands.command(
        name="loja_deletar",
        description="[Admin] Exclui permanentemente um comércio do banco de dados."
    )
    @app_commands.describe(id_loja="ID numérico da loja a ser excluída")
    @app_commands.checks.has_permissions(administrator=True)
    async def loja_deletar(self, interaction: discord.Interaction, id_loja: int):
        await interaction.response.defer(ephemeral=True)

        shop = await db.get_shop(id_loja)
        if not shop or shop["guild_id"] != interaction.guild_id:
            return await interaction.followup.send(
                embed=error_embed("Loja Inexistente", f"Nenhum comércio com ID `#{id_loja}` foi encontrado."),
                ephemeral=True
            )

        await db.delete_shop(id_loja)
        await interaction.followup.send(
            embed=success_embed("Comércio Removido", f"O estabelecimento **{shop['name']}** (ID: `#{id_loja}`) foi excluído."),
            ephemeral=True
        )


async def setup(bot: commands.Bot):
    await bot.add_cog(ShopsCog(bot))
