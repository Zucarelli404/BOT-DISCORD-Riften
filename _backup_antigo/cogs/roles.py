"""
Cog de Gestão de Cargos e Painéis Interativos (Auto-Cargos).
"""

import discord
from discord import app_commands
from discord.ext import commands
from typing import List
from utils.embeds import success_embed, error_embed, base_embed


class RoleButton(discord.ui.Button):
    def __init__(self, role: discord.Role, emoji: str = "🏷️"):
        super().__init__(
            label=role.name,
            style=discord.ButtonStyle.secondary,
            emoji=emoji,
            custom_id=f"role_btn:{role.id}"
        )
        self.role_id = role.id

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        role = guild.get_role(self.role_id)

        if not role:
            return await interaction.response.send_message(
                embed=error_embed("Cargo Não Encontrado", "Este cargo não existe mais no servidor."),
                ephemeral=True
            )

        try:
            if role in member.roles:
                await member.remove_roles(role, reason="Auto-Cargo: Auto-remoção pelo usuário")
                await interaction.response.send_message(
                    embed=success_embed("Cargo Removido", f"O cargo {role.mention} foi removido de você."),
                    ephemeral=True
                )
            else:
                await member.add_roles(role, reason="Auto-Cargo: Auto-atribuição pelo usuário")
                await interaction.response.send_message(
                    embed=success_embed("Cargo Adicionado", f"O cargo {role.mention} foi adicionado a você."),
                    ephemeral=True
                )
        except discord.Forbidden:
            await interaction.response.send_message(
                embed=error_embed("Erro de Permissão", f"O bot não possui permissão hierárquica para alterar o cargo {role.mention}."),
                ephemeral=True
            )


class RoleSelect(discord.ui.Select):
    def __init__(self, roles: List[discord.Role]):
        options = [
            discord.SelectOption(label=r.name, value=str(r.id), description=f"Alternar cargo {r.name}")
            for r in roles[:25]
        ]
        super().__init__(
            placeholder="Escolha seus cargos no menu abaixo...",
            min_values=1,
            max_values=len(options),
            options=options,
            custom_id="role_select:roles"
        )

    async def callback(self, interaction: discord.Interaction):
        guild = interaction.guild
        member = interaction.user
        added = []
        removed = []

        for val in self.values:
            role = guild.get_role(int(val))
            if not role:
                continue
            try:
                if role in member.roles:
                    await member.remove_roles(role, reason="Menu de Cargos")
                    removed.append(role.mention)
                else:
                    await member.add_roles(role, reason="Menu de Cargos")
                    added.append(role.mention)
            except discord.Forbidden:
                pass

        msg_parts = []
        if added:
            msg_parts.append(f"✅ **Adicionados:** {', '.join(added)}")
        if removed:
            msg_parts.append(f"❌ **Removidos:** {', '.join(removed)}")

        desc = "\n".join(msg_parts) if msg_parts else "Nenhuma alteração de cargo efetuada."
        await interaction.response.send_message(
            embed=base_embed("Atualização de Cargos", desc),
            ephemeral=True
        )


class RolesCog(commands.Cog, name="Gestão de Cargos"):
    def __init__(self, bot: commands.Bot):
        self.bot = bot

    @app_commands.command(name="painel_cargos", description="Cria um painel interativo com botões para os membros escolherem cargos.")
    @app_commands.describe(
        titulo="Título do painel",
        descricao="Instruções ou descrição para o painel",
        cargo1="Primeiro cargo",
        cargo2="Segundo cargo (opcional)",
        cargo3="Terceiro cargo (opcional)",
        cargo4="Quarto cargo (opcional)",
        cargo5="Quinto cargo (opcional)"
    )
    @app_commands.checks.has_permissions(manage_roles=True)
    async def painel_cargos(
        self,
        interaction: discord.Interaction,
        titulo: str,
        descricao: str,
        cargo1: discord.Role,
        cargo2: discord.Role = None,
        cargo3: discord.Role = None,
        cargo4: discord.Role = None,
        cargo5: discord.Role = None
    ):
        await interaction.response.defer(ephemeral=True)

        roles = [r for r in [cargo1, cargo2, cargo3, cargo4, cargo5] if r is not None]
        view = discord.ui.View(timeout=None)

        for role in roles:
            view.add_item(RoleButton(role=role))

        embed = base_embed(f"🎭 {titulo}", f"{descricao}\n\n*Clique nos botões abaixo para pegar ou remover seus cargos:*")
        
        await interaction.channel.send(embed=embed, view=view)
        await interaction.followup.send(embed=success_embed("Painel Criado!", "O painel de cargos foi enviado no canal com sucesso."), ephemeral=True)

    @app_commands.command(name="cargo_dar", description="Adiciona um cargo a um membro.")
    @app_commands.describe(membro="Membro que receberá o cargo", cargo="Cargo a ser concedido")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def cargo_dar(self, interaction: discord.Interaction, membro: discord.Member, cargo: discord.Role):
        await interaction.response.defer(ephemeral=True)
        try:
            await membro.add_roles(cargo, reason=f"Atribuído por {interaction.user.name}")
            await interaction.followup.send(
                embed=success_embed("Cargo Atribuído", f"O cargo {cargo.mention} foi entregue para {membro.mention}."),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", f"Não foi possível atribuir o cargo {cargo.mention}."),
                ephemeral=True
            )

    @app_commands.command(name="cargo_remover", description="Remove um cargo de um membro.")
    @app_commands.describe(membro="Membro do qual o cargo será removido", cargo="Cargo a ser retirado")
    @app_commands.checks.has_permissions(manage_roles=True)
    async def cargo_remover(self, interaction: discord.Interaction, membro: discord.Member, cargo: discord.Role):
        await interaction.response.defer(ephemeral=True)
        try:
            await membro.remove_roles(cargo, reason=f"Removido por {interaction.user.name}")
            await interaction.followup.send(
                embed=success_embed("Cargo Removido", f"O cargo {cargo.mention} foi retirado de {membro.mention}."),
                ephemeral=True
            )
        except discord.Forbidden:
            await interaction.followup.send(
                embed=error_embed("Permissão Insuficiente", f"Não foi possível remover o cargo {cargo.mention}."),
                ephemeral=True
            )


async def setup(bot: commands.Bot):
    await bot.add_cog(RolesCog(bot))
