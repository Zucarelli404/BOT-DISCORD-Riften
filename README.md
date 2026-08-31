# 🛡️ Bot de Gestão Discord (Riften)

Um bot completo, moderno e modular para Discord desenvolvido em **Python (discord.py 2.x)** com **Slash Commands (`/`)**, componentes visuais interativos (**Botões e Menus**) e banco de dados local assíncrono (**SQLite com aiosqlite**).

---

## ✨ Funcionalidades Principais

### 1. 🏰 Gestão de Clã, Facção & RPG
* **Cadastro e Ficha:** Registre membros do clã com nome de personagem, data de alistamento e notas (`/cla_registrar`).
* **Perfil do Membro:** Veja o cartão de perfil completo com pontuação de presenças e patente (`/cla_perfil`).
* **Hierarquia & Patentes:** Promoção e rebaixamento de membros com sincronização opcional de cargos no Discord (`/cla_promover`, `/cla_rebaixar`).
* **Chamadas e Eventos com Presença Interativa:** Crie eventos e missões com botões interativos (`✅ Confirmar`, `❌ Ausente`, `❔ Justificar`) que atualizam o painel em tempo real (`/evento_criar`).
* **Cálculo Automático de Presença:** Ao finalizar um evento (`/evento_fechar`), todos os membros confirmados ganham +1 presença automaticamente em suas fichas.

### 2. 📩 Sistema de Tickets & Atendimento Privado
* **Painel de Abertura:** Envia um painel estético com botão verde `📩 Abrir Ticket` (`/painel_ticket`).
* **Canais Privados Dinâmicos:** Cria automaticamente canais sob medida acessíveis apenas pelo autor e pela equipe de suporte configurada.
* **Controles Integrados:** Botões de `🔒 Fechar Ticket`, `🙋 Assumir Atendimento` e `🗑️ Deletar Canal`.

### 3. 🎭 Gestão de Classes & Alistamento da Guarda por Capitães
* **Boas-Vindas Temáticas:** Mensagem automática de recepção aos novos membros no canal configurado com a lore dos portões de Riften.
* **Painel Fixo de Classes (`/painel_boasvindas`):** Envia o painel interativo com os 3 caminhos:
  - 🏛️ **Cidadão:** Acesso imediato à cidade, tavernas e canais de RPG.
  - 💰 **Comerciante:** Acesso imediato às feiras, lojas e mercado.
  - ⚔️ **Guarda (Alistamento com Avaliação):** Exige preenchimento de ficha/motivação e envia uma solicitação de alistamento ao canal do **Quartel**.
* **Aprovação Exclusiva por Capitães:**
  - O painel de alistamento no quartel possui os botões `✅ Aprovar Alistamento` e `❌ Recusar Alistamento`.
  - **Apenas membros com o cargo de Capitão** (`/config_guarda`) ou Administradores conseguem clicar e aprovar.
  - Ao aprovar, o bot altera o nick do recruta para `[Guarda] Nome`, entrega o cargo de Guarda e notifica o usuário via DM!

### 4. 🏛️ Gestão Financeira, Tesouraria & Cofre Real
* **Painel Central Interativo (`/painel_financeiro`):**
  - Exibe o **Saldo do Cofre Real**, status contábil (Superávit/Déficit), total arrecadado, despesas e soldos da Guarda em tempo real.
  - **Botões com Modais Interativos:**
    - `📥 Depositar Ouro`: Registra entradas (impostos, doações, vendas).
    - `📤 Registrar Despesa`: Registra gastos e saques da cidade.
    - `🏰 Pagar Folha Geral`: Quita o soldo de toda a Guarda debitando do cofre.
    - `📑 Extrato Detalhado`: Relatório de lançamentos contábeis.
    - `🔄 Atualizar Painel`: Recarrega os valores instantaneamente.
* **Comandos Rápidos:**
  - `/tesouro_depositar [valor] [motivo]`: Entrada manual de fundos.
  - `/tesouro_sacar [valor] [motivo]`: Saída manual de fundos.
  - `/pagar_guarda`, `/pagar_folha_guarda`, `/extrato_guarda`, `/folha_historico`.

### 5. ⚒️ Sistema de Ofícios & Profissões (Coleta & Artesanato)
* **Profissões de Coleta (Para Cidadãos venderem aos Comerciantes):**
  - ⛏️ **Minerador**, 🎣 **Pescador**, 🎨 **Artesão**, 🏹 **Caçador**, 🌿 **Herbalista**, 🪓 **Lenhador**, 🌾 **Fazendeiro**.
* **Profissões de Artesanato (Profissões dos Comerciantes):**
  - 🛡️ **Ferreiro-Armeiro**, ⚔️ **Ferreiro-Armamentista**, 💍 **Joalheiro**, 🧵 **Alfaiate-Curtidor**, 🪵 **Carpinteiro**, 🍺 **Cervejeiro**, 🍲 **Cozinheiro**, 🧪 **Alquimista**.
* **Criação Automática de Cargos (`/criar_cargos_profissoes`):** Cria no servidor todos os cargos das profissões com cores temáticas.
* **Painel Interativo (`/painel_profissoes`):** Menu suspenso para os membros escolherem e alternarem seus ofícios.
* **Exibição na Ficha:** As profissões ativas aparecem diretamente no comando `/cla_perfil` e `/minhas_profissoes`.

### 6. ⚙️ Painel de Configurações Administrativas
* Visualize todas as configurações ativas com `/config_ver`.
* Configure canais e cargos facilmente com `/config_classes`, `/config_guarda`, `/config_boasvindas`, `/config_tickets` e `/config_logs`.

---

## 🚀 Como Configurar e Rodar o Bot

### 1. Pré-requisitos
* **Python 3.10 ou superior** instalado na máquina.
* Ter uma conta no [Discord](https://discord.com).

### 2. Criar a Aplicação no Portal de Desenvolvedores do Discord
1. Acesse o [Discord Developer Portal](https://discord.com/developers/applications).
2. Clique em **"New Application"** e dê um nome ao bot (ex: `Riften Bot`).
3. Vá na aba lateral **"Bot"**:
   - Clique em **"Reset Token"** (ou *Add Bot*) e copie o **Token** gerado (guarde com segurança).
   - Na seção **"Privileged Gateway Intents"**, ATIVE as seguintes opções (essenciais):
     - ✅ **PRESENCE INTENT**
     - ✅ **SERVER MEMBERS INTENT**
     - ✅ **MESSAGE CONTENT INTENT**
   - Clique em **"Save Changes"**.

### 3. Convidar o Bot para o seu Servidor
1. No menu lateral, acesse **"OAuth2"** > **"URL Generator"**.
2. Em **Scopes**, marque:
   - ✅ `bot`
   - ✅ `applications.commands`
3. Em **Bot Permissions**, selecione **Administrator** (ou permissões de Gerenciar Canais, Gerenciar Cargos, Enviar Mensagens, etc.).
4. Copie the URL gerada no final da página, cole no seu navegador e selecione seu servidor para autorizar a entrada do bot.

---

### 4. Configuração Local do Projeto

1. Abra o arquivo `.env` na raiz do projeto e cole o seu Token:
   ```env
   DISCORD_TOKEN=seu_token_aqui_sem_aspas
   ```

2. Instale as dependências (caso não tenha instalado):
   ```bash
   pip install -r requirements.txt
   ```

3. Inicie o bot:
   ```bash
   python main.py
   ```

Quando o bot iniciar, você verá no terminal a confirmação de que os Slash Commands foram sincronizados globalmente e que os módulos foram carregados!

---

## 📖 Lista Rápida de Comandos Slash (`/`)

| Comando | Permissão | Descrição |
| :--- | :--- | :--- |
| `/ajuda` | Todos | Exibe o menu com todos os comandos e guias. |
| `/cla_perfil [membro]` | Todos | Mostra a ficha, patente, presenças e profissões. |
| `/cla_membros` | Todos | Lista membros do clã ordenados por patente. |
| `/minhas_profissoes` | Todos | Exibe suas profissões de coleta e artesanato ativas. |
| `/extrato_guarda [membro]` | Todos | Consulta o extrato de soldos de um guarda. |
| `/pagamento_total` | Todos | Calcula o valor total a ser pago para toda a Guarda de Riften. |
| `/pagar_guarda [membro] [valor]` | Capitão / Admin | Emite pagamento de soldo com recibo e log. |
| `/pagar_folha_guarda [valor]` | Capitão / Admin | Paga o soldo de toda a guarnição em lote. |
| `/folha_historico` | Capitão / Admin | Exibe os últimos pagamentos feitos na guarda. |
| `/painel_relatorios` | Administrador / Oficial | Publica o Painel de Prisões, Procurados e Decretos. |
| `/painel_profissoes` | Administrador | Publica painel de seleção de Coleta e Artesanato. |
| `/criar_cargos_profissoes` | Administrador | Cria automaticamente todos os cargos de ofício no Discord. |
| `/painel_boasvindas` | Administrador | Publica o painel de registro de classes (Cidadão/Comerciante/Guarda). |
| `/painel_ticket` | Administrador | Publica o painel de atendimento/suporte no canal. |
| `/evento_criar` | Gerenciar Eventos | Abre uma chamada/missão com botões de presença. |
| `/evento_fechar` | Gerenciar Eventos | Encerra o evento e credita +1 presença aos confirmados. |
| `/config_ver` | Administrador | Exibe os canais e cargos configurados no servidor. |
| `/config_classes` | Administrador | Define os cargos para Cidadão, Comerciante e Guarda. |
| `/config_guarda` | Administrador | Define o cargo de Capitão e o canal do quartel. |
| `/config_boasvindas` | Administrador | Define canal de boas-vindas e auto-role de entrada. |
| `/config_tickets` | Administrador | Define categoria, cargo de suporte e logs de tickets. |

---

## 🗄️ Estrutura de Diretórios

```
BOT-DISCORD-Riften/
├── cogs/
│   ├── admin.py          # Configurações do servidor e permissões
│   ├── clan_rpg.py       # Gestão de Clã, Patentes e Eventos Interativos
│   ├── guard_payroll.py  # Folha de Pagamentos e Soldos da Guarda
│   ├── professions.py    # Profissões de Coleta e Artesanato dos Comerciantes
│   ├── roles.py          # Gestão de Cargos e Menus de Auto-Cargos
│   ├── tickets.py        # Sistema de Tickets e Suporte Privado
│   └── welcome.py        # Boas-vindas, Registro e Alistamento na Guarda
├── database/
│   ├── db.py             # Banco SQLite assíncrono (aiosqlite)
│   └── riften_bot.db     # Arquivo do banco de dados (gerado automaticamente)
├── utils/
│   └── embeds.py         # Gerador de Embeds padronizados e elegantes
├── .env                  # Configurações e Token seguro
├── .env.example          # Exemplo de configuração
├── config.py             # Carregador de variáveis de ambiente
├── main.py               # Arquivo principal de inicialização
├── requirements.txt      # Dependências Python
└── README.md             # Documentação oficial
```
