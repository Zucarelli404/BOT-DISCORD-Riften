"""
Gerenciador de Banco de Dados assíncrono usando aiosqlite.
"""

import time
import aiosqlite
from typing import Optional, List, Dict, Any
from pathlib import Path
from config import DATABASE_PATH

# Allowlist de colunas válidas em guild_settings para prevenir SQL injection
_VALID_GUILD_SETTINGS_COLUMNS = {
    "welcome_channel_id", "welcome_message", "autorole_id", "log_channel_id",
    "ticket_category_id", "ticket_support_role_id", "ticket_log_channel_id",
    "role_cidadao_id", "role_comerciante_id", "role_guarda_id", "role_capitao_id",
    "guard_requests_channel_id", "guard_hierarchy_channel_id", "guard_hierarchy_message_id",
    "guard_barracks_channel_id", "guard_barracks_message_id",
    "guard_reports_channel_id", "guard_reports_message_id",
}

# Cache simples em memória para guild_settings (TTL: 60 segundos)
_guild_settings_cache: Dict[int, Dict] = {}
_guild_settings_cache_ts: Dict[int, float] = {}
_SETTINGS_CACHE_TTL = 60.0  # segundos


class Database:
    def __init__(self, db_path: Path = DATABASE_PATH):
        self.db_path = db_path

    async def init_db(self):
        """Inicializa as tabelas do banco de dados caso não existam."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            # Ativa WAL mode para melhor concorrência (leituras não bloqueiam escritas)
            await db.execute("PRAGMA journal_mode = WAL;")
            await db.execute("PRAGMA foreign_keys = ON;")
            await db.execute("PRAGMA synchronous = NORMAL;")

            # 1. Configurações por Guild/Servidor
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guild_settings (
                    guild_id INTEGER PRIMARY KEY,
                    welcome_channel_id INTEGER,
                    welcome_message TEXT,
                    autorole_id INTEGER,
                    log_channel_id INTEGER,
                    ticket_category_id INTEGER,
                    ticket_support_role_id INTEGER,
                    ticket_log_channel_id INTEGER,
                    role_cidadao_id INTEGER,
                    role_comerciante_id INTEGER,
                    role_guarda_id INTEGER,
                    role_capitao_id INTEGER,
                    guard_requests_channel_id INTEGER
                );
            """)

            # Adiciona colunas retrocompatíveis caso a tabela já exista
            for col in [
                "role_cidadao_id", "role_comerciante_id", "role_guarda_id",
                "role_capitao_id", "guard_requests_channel_id",
                "guard_hierarchy_channel_id", "guard_hierarchy_message_id",
                "guard_barracks_channel_id", "guard_barracks_message_id",
                "guard_reports_channel_id", "guard_reports_message_id"
            ]:
                try:
                    await db.execute(f"ALTER TABLE guild_settings ADD COLUMN {col} INTEGER;")
                except Exception:
                    pass

            # 1.1 Tabelas de Relatórios Militares: Prisões, Procurados e Decretos
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guard_arrests (
                    arrest_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    prisoner_name TEXT NOT NULL,
                    crime TEXT NOT NULL,
                    sentence TEXT NOT NULL,
                    officer_id INTEGER NOT NULL,
                    notes TEXT DEFAULT '',
                    status TEXT DEFAULT 'Preso', -- 'Preso', 'Liberado', 'Fiança Paga', 'Fugitivo'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS guard_wanted (
                    wanted_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    target_name TEXT NOT NULL,
                    bounty INTEGER DEFAULT 0,
                    crimes TEXT NOT NULL,
                    danger_level TEXT DEFAULT 'Médio', -- 'Baixo', 'Médio', 'Alto', 'Extremo ⚠️'
                    reported_by INTEGER NOT NULL,
                    status TEXT DEFAULT 'Ativo', -- 'Ativo', 'Capturado', 'Eliminado'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            await db.execute("""
                CREATE TABLE IF NOT EXISTS guard_decrees (
                    decree_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    decree_number INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    author_id INTEGER NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # Tabela de Pedidos de Alistamento na Guarda
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guard_applications (
                    app_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    char_name TEXT NOT NULL,
                    bio TEXT DEFAULT '',
                    status TEXT DEFAULT 'pending', -- 'pending', 'approved', 'rejected'
                    message_id INTEGER DEFAULT NULL,
                    channel_id INTEGER DEFAULT NULL,
                    reviewed_by INTEGER DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    reviewed_at TIMESTAMP DEFAULT NULL
                );
            """)

            # 2. Membros de Clã / RPG / Facção
            await db.execute("""
                CREATE TABLE IF NOT EXISTS clan_members (
                    user_id INTEGER,
                    guild_id INTEGER,
                    char_name TEXT,
                    rank_name TEXT DEFAULT 'Recruta',
                    attendance_count INTEGER DEFAULT 0,
                    joined_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    promotion_notified INTEGER DEFAULT 0,
                    notes TEXT DEFAULT '',
                    PRIMARY KEY (user_id, guild_id)
                );
            """)

            try:
                await db.execute("ALTER TABLE clan_members ADD COLUMN promotion_notified INTEGER DEFAULT 0;")
            except Exception:
                pass

            try:
                await db.execute("ALTER TABLE clan_members ADD COLUMN clan_id INTEGER DEFAULT NULL;")
            except Exception:
                pass

            try:
                await db.execute("ALTER TABLE clan_members ADD COLUMN clan_role TEXT DEFAULT 'Membro';")
            except Exception:
                pass

            # 2.1 Casas Nobres & Clãs
            await db.execute("""
                CREATE TABLE IF NOT EXISTS clans (
                    clan_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    tag TEXT DEFAULT '',
                    leader_id INTEGER NOT NULL,
                    focus TEXT NOT NULL DEFAULT 'Comércio', -- 'Mercenário', 'Comércio', 'Militar', 'Produção & Artesanato', 'Diplomacia & Nobreza', 'Submundo'
                    motto TEXT DEFAULT '',
                    description TEXT DEFAULT '',
                    treasury INTEGER DEFAULT 0,
                    role_id INTEGER DEFAULT NULL,
                    level INTEGER DEFAULT 1,
                    reputation INTEGER DEFAULT 0,
                    banner_url TEXT DEFAULT '',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # 3. Eventos de Clã / Missões / Chamadas
            await db.execute("""
                CREATE TABLE IF NOT EXISTS clan_events (
                    event_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    title TEXT NOT NULL,
                    description TEXT,
                    creator_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    message_id INTEGER NOT NULL,
                    status TEXT DEFAULT 'active',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # 4. Lista de Presença dos Eventos
            await db.execute("""
                CREATE TABLE IF NOT EXISTS event_attendance (
                    event_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    status TEXT NOT NULL, -- 'confirmed', 'absent', 'excused'
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (event_id, user_id),
                    FOREIGN KEY (event_id) REFERENCES clan_events (event_id) ON DELETE CASCADE
                );
            """)

            # 5. Tickets de Atendimento
            await db.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    ticket_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    channel_id INTEGER NOT NULL,
                    status TEXT DEFAULT 'open', -- 'open', 'closed'
                    claimed_by INTEGER DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    closed_at TIMESTAMP DEFAULT NULL
                );
            """)

            # 6. Folha de Pagamentos / Soldos da Guarda
            await db.execute("""
                CREATE TABLE IF NOT EXISTS guard_payroll (
                    payment_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    guard_id INTEGER NOT NULL,
                    amount INTEGER NOT NULL,
                    currency_name TEXT DEFAULT 'Moedas de Ouro',
                    paid_by INTEGER NOT NULL,
                    reason TEXT DEFAULT 'Soldo Regular',
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # 7. Profissões dos Membros (Coleta & Artesanato)
            await db.execute("""
                CREATE TABLE IF NOT EXISTS member_professions (
                    user_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    gathering_prof TEXT DEFAULT NULL,
                    crafting_prof TEXT DEFAULT NULL,
                    gathering_level TEXT DEFAULT 'Novato',
                    crafting_level TEXT DEFAULT 'Novato',
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id)
                );
            """)

            for col in ["gathering_level", "crafting_level"]:
                try:
                    await db.execute(f"ALTER TABLE member_professions ADD COLUMN {col} TEXT DEFAULT 'Novato';")
                except Exception:
                    pass

            # 8. Cofre Real & Tesouraria de Riften
            await db.execute("""
                CREATE TABLE IF NOT EXISTS treasury_vault (
                    guild_id INTEGER PRIMARY KEY,
                    balance INTEGER DEFAULT 0,
                    currency_name TEXT DEFAULT 'Moedas de Ouro',
                    vault_name TEXT DEFAULT 'Cofre Real de Riften'
                );
            """)

            # 9. Transações do Tesouro
            await db.execute("""
                CREATE TABLE IF NOT EXISTS treasury_transactions (
                    trans_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    type TEXT NOT NULL, -- 'deposit', 'withdrawal', 'guard_salary'
                    amount INTEGER NOT NULL,
                    performed_by INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                );
            """)

            # 10. Comércios & Lojas do Reino / Casas Nobres
            await db.execute("""
                CREATE TABLE IF NOT EXISTS shops (
                    shop_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL, -- 'Ferraria', 'Alquimia', 'Taverna', 'Alfaiataria', 'Marcenaria', 'Armazém Geral', etc.
                    description TEXT DEFAULT '',
                    owner_id INTEGER DEFAULT NULL, -- NULL se pertencer ao Reino / sem dono
                    clan_id INTEGER DEFAULT NULL,  -- Casa Nobre / Clã proprietário do comércio
                    sale_price INTEGER DEFAULT 0,  -- Preço de compra se à venda
                    is_for_sale INTEGER DEFAULT 1, -- 1 = à venda, 0 = não está à venda
                    balance INTEGER DEFAULT 0,     -- Saldo/Cofre próprio da loja
                    level INTEGER DEFAULT 1,       -- Nível/Evolução da loja
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (clan_id) REFERENCES clans (clan_id) ON DELETE SET NULL
                );
            """)

            try:
                await db.execute("ALTER TABLE shops ADD COLUMN clan_id INTEGER DEFAULT NULL;")
            except Exception:
                pass

            # 11. Trabalhadores Reais Contratados pelas Lojas
            await db.execute("""
                CREATE TABLE IF NOT EXISTS shop_employees (
                    employee_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shop_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    job_title TEXT NOT NULL, -- 'Balconista', 'Mestre Forjador', 'Aprendiz', 'Gerente', 'Coletor Chefe', etc.
                    salary INTEGER NOT NULL DEFAULT 0, -- Salário acordado
                    total_shifts INTEGER DEFAULT 0,    -- Total de jornadas/pontos computados
                    total_earned INTEGER DEFAULT 0,    -- Total de moedas recebidas acumulado
                    status TEXT DEFAULT 'active',      -- 'active', 'fired'
                    hired_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (shop_id) REFERENCES shops (shop_id) ON DELETE CASCADE
                );
            """)

            # 12. Registros de Trabalho / Ponto / Produção dos Funcionários
            await db.execute("""
                CREATE TABLE IF NOT EXISTS shop_work_logs (
                    log_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shop_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    user_id INTEGER NOT NULL,
                    work_type TEXT DEFAULT 'Jornada Padrão',
                    notes TEXT DEFAULT '',
                    status TEXT DEFAULT 'approved', -- 'approved', 'pending'
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (shop_id) REFERENCES shops (shop_id) ON DELETE CASCADE
                );
            """)

            # 13. Transações Financeiras das Lojas
            await db.execute("""
                CREATE TABLE IF NOT EXISTS shop_transactions (
                    trans_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    shop_id INTEGER NOT NULL,
                    guild_id INTEGER NOT NULL,
                    type TEXT NOT NULL, -- 'deposit', 'withdrawal', 'salary_paid', 'purchase', 'sale_revenue'
                    amount INTEGER NOT NULL,
                    performed_by INTEGER NOT NULL,
                    description TEXT NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (shop_id) REFERENCES shops (shop_id) ON DELETE CASCADE
                );
            """)

            # 13. Colunas extras retrocompatíveis para member_professions
            # (a tabela já foi criada na seção 7 acima; aqui só garantimos as colunas opcionais)
            for col_def in [
                "char_name TEXT DEFAULT ''",
                "profession TEXT DEFAULT ''",
                "category TEXT DEFAULT ''",
                "level TEXT DEFAULT 'Novato'",
                "lore TEXT DEFAULT ''",
                "craft_points INTEGER DEFAULT 0",
            ]:
                col_name = col_def.split()[0]
                try:
                    await db.execute(f"ALTER TABLE member_professions ADD COLUMN {col_def};")
                except Exception:
                    pass

            # 14. Mural de Encomendas & Pedidos para Produtores / Coletores
            await db.execute("""
                CREATE TABLE IF NOT EXISTS market_orders (
                    order_id INTEGER PRIMARY KEY AUTOINCREMENT,
                    guild_id INTEGER NOT NULL,
                    requester_id INTEGER NOT NULL,
                    item_title TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'Coleta',
                    reward TEXT DEFAULT '',
                    deadline TEXT DEFAULT '',
                    details TEXT DEFAULT '',
                    status TEXT DEFAULT 'open',
                    claimed_by INTEGER DEFAULT NULL,
                    channel_id INTEGER DEFAULT NULL,
                    message_id INTEGER DEFAULT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    completed_at TIMESTAMP DEFAULT NULL
                );
            """)

            # Índices de Performance nas tabelas de histórico e transações
            await db.execute("CREATE INDEX IF NOT EXISTS idx_guard_payroll_guild ON guard_payroll(guild_id, created_at);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_treasury_trans_guild ON treasury_transactions(guild_id, created_at);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_shop_trans_shop ON shop_transactions(shop_id, created_at);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_clan_members_guild ON clan_members(guild_id);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_clan_events_guild ON clan_events(guild_id, status);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_market_orders_guild ON market_orders(guild_id, status);")
            await db.execute("CREATE INDEX IF NOT EXISTS idx_guard_applications_guild ON guard_applications(guild_id, status);")

            await db.commit()


    # ==========================================
    # MÉTODOS: GUILD SETTINGS
    # ==========================================
    async def get_guild_settings(self, guild_id: int) -> Optional[Dict[str, Any]]:
        """Retorna as configurações da guild com cache em memória (TTL 60s)."""
        now = time.monotonic()
        if (
            guild_id in _guild_settings_cache
            and now - _guild_settings_cache_ts.get(guild_id, 0) < _SETTINGS_CACHE_TTL
        ):
            return _guild_settings_cache[guild_id]

        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,))
            row = await cursor.fetchone()
            result = dict(row) if row else None
            _guild_settings_cache[guild_id] = result
            _guild_settings_cache_ts[guild_id] = now
            return result

    def _invalidate_settings_cache(self, guild_id: int):
        """Invalida o cache das configurações de uma guild após atualização."""
        _guild_settings_cache.pop(guild_id, None)
        _guild_settings_cache_ts.pop(guild_id, None)

    async def update_guild_setting(self, guild_id: int, key: str, value: Any):
        """Atualiza uma configuração da guild. Usa allowlist para prevenir SQL injection."""
        if key not in _VALID_GUILD_SETTINGS_COLUMNS:
            raise ValueError(f"Coluna de configuração inválida ou não permitida: '{key}'")
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO guild_settings (guild_id, {key})
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET {key} = excluded.{key};
            """.format(key=key), (guild_id, value))
            await db.commit()
        self._invalidate_settings_cache(guild_id)

    async def set_guard_hierarchy_panel(self, guild_id: int, channel_id: int, message_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO guild_settings (guild_id, guard_hierarchy_channel_id, guard_hierarchy_message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    guard_hierarchy_channel_id = excluded.guard_hierarchy_channel_id,
                    guard_hierarchy_message_id = excluded.guard_hierarchy_message_id;
            """, (guild_id, channel_id, message_id))
            await db.commit()

    async def get_guard_hierarchy_panels(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT guild_id, guard_hierarchy_channel_id, guard_hierarchy_message_id
                FROM guild_settings
                WHERE guard_hierarchy_channel_id IS NOT NULL AND guard_hierarchy_message_id IS NOT NULL;
            """)
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def set_guard_barracks_panel(self, guild_id: int, channel_id: int, message_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO guild_settings (guild_id, guard_barracks_channel_id, guard_barracks_message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    guard_barracks_channel_id = excluded.guard_barracks_channel_id,
                    guard_barracks_message_id = excluded.guard_barracks_message_id;
            """, (guild_id, channel_id, message_id))
            await db.commit()

    async def get_guard_barracks_panels(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT guild_id, guard_barracks_channel_id, guard_barracks_message_id
                FROM guild_settings
                WHERE guard_barracks_channel_id IS NOT NULL AND guard_barracks_message_id IS NOT NULL;
            """)
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def set_guard_reports_panel(self, guild_id: int, channel_id: int, message_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO guild_settings (guild_id, guard_reports_channel_id, guard_reports_message_id)
                VALUES (?, ?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET
                    guard_reports_channel_id = excluded.guard_reports_channel_id,
                    guard_reports_message_id = excluded.guard_reports_message_id;
            """, (guild_id, channel_id, message_id))
            await db.commit()

    async def get_guard_reports_panels(self) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT guild_id, guard_reports_channel_id, guard_reports_message_id
                FROM guild_settings
                WHERE guard_reports_channel_id IS NOT NULL AND guard_reports_message_id IS NOT NULL;
            """)
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    # ==========================================
    # MÉTODOS: CLÃ / RPG
    # ==========================================
    async def get_clan_member(self, user_id: int, guild_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM clan_members WHERE user_id = ? AND guild_id = ?",
                (user_id, guild_id)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def register_or_update_clan_member(
        self, user_id: int, guild_id: int, char_name: str, rank_name: str = "Recruta", notes: str = ""
    ):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO clan_members (user_id, guild_id, char_name, rank_name, notes)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    char_name = excluded.char_name,
                    rank_name = excluded.rank_name,
                    notes = excluded.notes;
            """, (user_id, guild_id, char_name, rank_name, notes))
            await db.commit()

    async def set_clan_rank(self, user_id: int, guild_id: int, new_rank: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members SET rank_name = ? WHERE user_id = ? AND guild_id = ?
            """, (new_rank, user_id, guild_id))
            await db.commit()

    async def get_all_clan_members(self, guild_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM clan_members WHERE guild_id = ? ORDER BY rank_name ASC, attendance_count DESC",
                (guild_id,)
            )
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_guards_eligible_for_promotion(self, days: int = 7) -> List[Dict[str, Any]]:
        """Retorna recrutas que completaram X dias de serviço e ainda não foram notificados."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT *, CAST((julianday('now') - julianday(joined_at)) AS INTEGER) AS days_in_service
                FROM clan_members
                WHERE LOWER(rank_name) LIKE '%recruta%'
                  AND (julianday('now') - julianday(joined_at)) >= ?
                  AND promotion_notified = 0;
            """, (days,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def mark_promotion_notified(self, user_id: int, guild_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members
                SET promotion_notified = 1
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))
            await db.commit()

    # ==========================================
    # MÉTODOS: CASAS NOBRES & CLÃS
    # ==========================================
    async def create_clan(
        self, guild_id: int, name: str, leader_id: int, focus: str = "Comércio",
        motto: str = "", tag: str = "", description: str = "", role_id: Optional[int] = None
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO clans (guild_id, name, leader_id, focus, motto, tag, description, role_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (guild_id, name, leader_id, focus, motto, tag, description, role_id))
            clan_id = cursor.lastrowid
            
            # Adiciona o líder ao clã como 'Líder / Patriarca'
            await db.execute("""
                UPDATE clan_members
                SET clan_id = ?, clan_role = 'Líder'
                WHERE user_id = ? AND guild_id = ?
            """, (clan_id, leader_id, guild_id))
            
            await db.commit()
            return clan_id

    async def get_clan(self, clan_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM clans WHERE clan_id = ?", (clan_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_clan_by_name(self, guild_id: int, name: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM clans WHERE guild_id = ? AND LOWER(name) = LOWER(?)",
                (guild_id, name)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_user_clan(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        """Retorna os dados do clã ao qual o usuário pertence nesta guild."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT c.*, cm.clan_role
                FROM clan_members cm
                JOIN clans c ON cm.clan_id = c.clan_id
                WHERE cm.guild_id = ? AND cm.user_id = ?;
            """, (guild_id, user_id))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_all_clans(self, guild_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT c.*, COUNT(cm.user_id) AS member_count
                FROM clans c
                LEFT JOIN clan_members cm ON c.clan_id = cm.clan_id
                WHERE c.guild_id = ?
                GROUP BY c.clan_id
                ORDER BY c.level DESC, c.treasury DESC, c.name ASC
            """, (guild_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_clan_members_list(self, clan_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM clan_members WHERE clan_id = ? ORDER BY 
                CASE clan_role
                    WHEN 'Líder' THEN 1
                    WHEN 'Nobre' THEN 2
                    WHEN 'Comandante' THEN 3
                    WHEN 'Oficial' THEN 4
                    WHEN 'Membro' THEN 5
                    ELSE 6
                END, char_name ASC
            """, (clan_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def join_clan(self, clan_id: int, user_id: int, guild_id: int, clan_role: str = "Membro"):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members
                SET clan_id = ?, clan_role = ?
                WHERE user_id = ? AND guild_id = ?
            """, (clan_id, clan_role, user_id, guild_id))
            await db.commit()

    async def leave_clan(self, user_id: int, guild_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members
                SET clan_id = NULL, clan_role = 'Membro'
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))
            await db.commit()

    async def update_clan_treasury(self, clan_id: int, amount: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clans SET treasury = treasury + ? WHERE clan_id = ?
            """, (amount, clan_id))
            await db.commit()
            cursor = await db.execute("SELECT treasury FROM clans WHERE clan_id = ?", (clan_id,))
            row = await cursor.fetchone()
            return row[0] if row else 0

    async def update_clan_motto(self, clan_id: int, motto: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE clans SET motto = ? WHERE clan_id = ?", (motto, clan_id))
            await db.commit()

    async def update_clan_role(self, clan_id: int, user_id: int, new_role: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members SET clan_role = ? WHERE clan_id = ? AND user_id = ?
            """, (new_role, clan_id, user_id))
            await db.commit()

    async def delete_clan(self, clan_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE clan_members SET clan_id = NULL, clan_role = 'Membro' WHERE clan_id = ?", (clan_id,))
            await db.execute("DELETE FROM clans WHERE clan_id = ?", (clan_id,))
            await db.commit()

    # ==========================================
    # MÉTODOS: EVENTOS & PRESENÇA
    # ==========================================
    async def create_event(
        self, guild_id: int, title: str, description: str, creator_id: int, channel_id: int, message_id: int
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO clan_events (guild_id, title, description, creator_id, channel_id, message_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (guild_id, title, description, creator_id, channel_id, message_id))
            await db.commit()
            return cursor.lastrowid

    async def get_event(self, event_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM clan_events WHERE event_id = ?", (event_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_event_by_message(self, message_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM clan_events WHERE message_id = ?", (message_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def close_event(self, event_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("UPDATE clan_events SET status = 'closed' WHERE event_id = ?", (event_id,))
            # Adiciona +1 presença para todos os confirmados no membro do clã
            await db.execute("""
                UPDATE clan_members
                SET attendance_count = attendance_count + 1
                WHERE (user_id, guild_id) IN (
                    SELECT user_id, guild_id FROM event_attendance
                    WHERE event_id = ? AND status = 'confirmed'
                );
            """, (event_id,))
            await db.commit()

    async def set_attendance(self, event_id: int, user_id: int, guild_id: int, status: str):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO event_attendance (event_id, user_id, guild_id, status)
                VALUES (?, ?, ?, ?)
                ON CONFLICT(event_id, user_id) DO UPDATE SET
                    status = excluded.status,
                    updated_at = CURRENT_TIMESTAMP;
            """, (event_id, user_id, guild_id, status))
            await db.commit()

    async def set_event_attendance(self, event_id: int, user_id: int, guild_id: int, status: str):
        return await self.set_attendance(event_id, user_id, guild_id, status)

    async def get_event_attendance(self, event_id: int) -> List[Dict[str, Any]]:
        return await self.get_event_attendees(event_id)

    async def increment_attendance(self, user_id: int, guild_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE clan_members
                SET attendance_count = attendance_count + 1
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))
            await db.commit()

    async def get_treasury_vault(self, guild_id: int) -> Dict[str, Any]:
        return await self.get_treasury_summary(guild_id)


    # ==========================================
    # MÉTODOS: TICKETS
    # ==========================================
    async def create_ticket(self, guild_id: int, user_id: int, channel_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO tickets (guild_id, user_id, channel_id)
                VALUES (?, ?, ?)
            """, (guild_id, user_id, channel_id))
            await db.commit()
            return cursor.lastrowid

    async def get_ticket_by_channel(self, channel_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM tickets WHERE channel_id = ?", (channel_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_user_open_ticket(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM tickets WHERE guild_id = ? AND user_id = ? AND status = 'open'",
                (guild_id, user_id)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def claim_ticket(self, channel_id: int, claimed_by: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(
                "UPDATE tickets SET claimed_by = ? WHERE channel_id = ?",
                (claimed_by, channel_id)
            )
            await db.commit()

    async def close_ticket(self, channel_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE tickets
                SET status = 'closed', closed_at = CURRENT_TIMESTAMP
                WHERE channel_id = ?
            """, (channel_id,))
            await db.commit()

    # ==========================================
    # MÉTODOS: ALISTAMENTO DA GUARDA
    # ==========================================
    async def create_guard_application(
        self, guild_id: int, user_id: int, char_name: str, bio: str, message_id: int = None, channel_id: int = None
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO guard_applications (guild_id, user_id, char_name, bio, message_id, channel_id)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (guild_id, user_id, char_name, bio, message_id, channel_id))
            await db.commit()
            return cursor.lastrowid

    async def get_guard_application(self, app_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM guard_applications WHERE app_id = ?", (app_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_guard_application_by_message(self, guild_id: int, message_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM guard_applications WHERE guild_id = ? AND message_id = ? ORDER BY app_id DESC LIMIT 1",
                (guild_id, message_id)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_pending_guard_application(self, guild_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute(
                "SELECT * FROM guard_applications WHERE guild_id = ? AND user_id = ? AND status = 'pending'",
                (guild_id, user_id)
            )
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def update_guard_application_status(self, app_id: int, status: str, reviewed_by: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE guard_applications
                SET status = ?, reviewed_by = ?, reviewed_at = CURRENT_TIMESTAMP
                WHERE app_id = ?
            """, (status, reviewed_by, app_id))
            await db.commit()

    # ==========================================
    # MÉTODOS: FOLHA DE PAGAMENTOS DA GUARDA
    # ==========================================
    async def add_guard_payment(
        self, guild_id: int, guard_id: int, amount: int, paid_by: int, reason: str = "Soldo Regular", currency: str = "Moedas de Ouro"
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO guard_payroll (guild_id, guard_id, amount, paid_by, reason, currency_name)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (guild_id, guard_id, amount, paid_by, reason, currency))
            await db.commit()
            return cursor.lastrowid

    async def get_guard_payments(self, guild_id: int, guard_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM guard_payroll
                WHERE guild_id = ? AND guard_id = ?
                ORDER BY created_at DESC
            """, (guild_id, guard_id))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_guild_payroll_history(self, guild_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM guard_payroll
                WHERE guild_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (guild_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_guard_total_received(self, guild_id: int, guard_id: int) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                SELECT COALESCE(SUM(amount), 0) FROM guard_payroll
                WHERE guild_id = ? AND guard_id = ?
            """, (guild_id, guard_id))
            row = await cursor.fetchone()
            return row[0] if row else 0

    # ==========================================
    # MÉTODOS: PROFISSÕES (COLETA & ARTESANATO)
    # ==========================================
    async def get_member_professions(self, user_id: int, guild_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM member_professions
                WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def set_member_profession(
        self, user_id: int, guild_id: int, prof_type: str, prof_name: str
    ):
        col = "gathering_prof" if prof_type == "gathering" else "crafting_prof"
        level_col = "gathering_level" if prof_type == "gathering" else "crafting_level"
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(f"""
                INSERT INTO member_professions (user_id, guild_id, {col}, {level_col}, updated_at)
                VALUES (?, ?, ?, 'Novato', CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    {col} = excluded.{col},
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, prof_name))
            await db.commit()

    async def set_member_profession_level(
        self, user_id: int, guild_id: int, prof_type: str, level: str
    ):
        level_col = "gathering_level" if prof_type == "gathering" else "crafting_level"
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(f"""
                INSERT INTO member_professions (user_id, guild_id, {level_col}, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    {level_col} = excluded.{level_col},
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, level))
            await db.commit()

    # ==========================================
    # MÉTODOS: TESOURARIA & COFRE REAL
    # ==========================================
    async def get_vault(self, guild_id: int) -> Dict[str, Any]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM treasury_vault WHERE guild_id = ?", (guild_id,))
            row = await cursor.fetchone()
            if not row:
                await db.execute(
                    "INSERT INTO treasury_vault (guild_id, balance) VALUES (?, 0)",
                    (guild_id,)
                )
                await db.commit()
                return {"guild_id": guild_id, "balance": 0, "currency_name": "Moedas de Ouro", "vault_name": "Cofre Real de Riften"}
            return dict(row)

    async def add_treasury_transaction(
        self, guild_id: int, trans_type: str, amount: int, performed_by: int, description: str
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            # 1. Registra a transação
            cursor = await db.execute("""
                INSERT INTO treasury_transactions (guild_id, type, amount, performed_by, description)
                VALUES (?, ?, ?, ?, ?)
            """, (guild_id, trans_type, amount, performed_by, description))
            trans_id = cursor.lastrowid

            # 2. Atualiza o saldo do cofre
            # Garante que o cofre existe
            await db.execute("""
                INSERT INTO treasury_vault (guild_id, balance) VALUES (?, 0)
                ON CONFLICT(guild_id) DO NOTHING;
            """, (guild_id,))

            delta = amount if trans_type == "deposit" else -amount
            await db.execute("""
                UPDATE treasury_vault
                SET balance = balance + ?
                WHERE guild_id = ?;
            """, (delta, guild_id))

            await db.commit()
            return trans_id

    async def get_treasury_transactions(self, guild_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM treasury_transactions
                WHERE guild_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (guild_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_treasury_summary(self, guild_id: int) -> Dict[str, Any]:
        async with aiosqlite.connect(self.db_path) as db:
            vault = await self.get_vault(guild_id)

            # Total depositado
            cursor = await db.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM treasury_transactions WHERE guild_id = ? AND type = 'deposit'",
                (guild_id,)
            )
            total_income = (await cursor.fetchone())[0]

            # Total despesas
            cursor = await db.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM treasury_transactions WHERE guild_id = ? AND type IN ('withdrawal', 'guard_salary')",
                (guild_id,)
            )
            total_expenses = (await cursor.fetchone())[0]

            # Total pago especificamente a guardas
            cursor = await db.execute(
                "SELECT COALESCE(SUM(amount), 0) FROM guard_payroll WHERE guild_id = ?",
                (guild_id,)
            )
            total_guards_paid = (await cursor.fetchone())[0]

            return {
                "balance": vault["balance"],
                "currency_name": vault.get("currency_name", "Moedas de Ouro"),
                "total_income": total_income,
                "total_expenses": total_expenses,
                "total_guards_paid": total_guards_paid
            }

    # ==========================================
    # MÉTODOS: COMÉRCIOS & CASAS NOBRES
    # ==========================================
    async def create_shop(
        self, guild_id: int, name: str, category: str, description: str = "",
        sale_price: int = 0, owner_id: Optional[int] = None, is_for_sale: int = 1,
        clan_id: Optional[int] = None
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO shops (guild_id, name, category, description, sale_price, owner_id, is_for_sale, clan_id)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (guild_id, name, category, description, sale_price, owner_id, is_for_sale, clan_id))
            await db.commit()
            return cursor.lastrowid

    async def get_shop(self, shop_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT s.*, c.name AS clan_name, c.tag AS clan_tag, c.focus AS clan_focus, c.leader_id AS clan_leader_id
                FROM shops s
                LEFT JOIN clans c ON s.clan_id = c.clan_id
                WHERE s.shop_id = ?
            """, (shop_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_shop_by_name(self, guild_id: int, name: str) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT s.*, c.name AS clan_name, c.tag AS clan_tag
                FROM shops s
                LEFT JOIN clans c ON s.clan_id = c.clan_id
                WHERE s.guild_id = ? AND LOWER(s.name) = LOWER(?)
            """, (guild_id, name.strip()))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_guild_shops(self, guild_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT s.*, c.name AS clan_name, c.tag AS clan_tag
                FROM shops s
                LEFT JOIN clans c ON s.clan_id = c.clan_id
                WHERE s.guild_id = ?
                ORDER BY s.clan_id DESC, s.shop_id ASC
            """, (guild_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_clan_shops(self, clan_id: int, guild_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT s.*, c.name AS clan_name, c.tag AS clan_tag
                FROM shops s
                JOIN clans c ON s.clan_id = c.clan_id
                WHERE s.clan_id = ? AND s.guild_id = ?
                ORDER BY s.shop_id ASC
            """, (clan_id, guild_id))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_shops_for_sale(self, guild_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT s.*, c.name AS clan_name, c.tag AS clan_tag
                FROM shops s
                LEFT JOIN clans c ON s.clan_id = c.clan_id
                WHERE s.guild_id = ? AND s.is_for_sale = 1
                ORDER BY s.sale_price ASC
            """, (guild_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def buy_shop_for_clan(
        self, shop_id: int, clan_id: int, buyer_id: int, price: int, guild_id: int
    ) -> bool:
        """Compra um comércio para o Clã usando moedas da Tesouraria do Clã."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT treasury, name FROM clans WHERE clan_id = ?", (clan_id,))
            clan_row = await cursor.fetchone()
            if not clan_row:
                return False
            
            treasury = clan_row["treasury"] or 0
            if treasury < price:
                return False

            # 1. Debita da tesouraria do Clã
            await db.execute("UPDATE clans SET treasury = treasury - ? WHERE clan_id = ?", (price, clan_id))

            # 2. Transfere a posse do comércio para o Clã
            await db.execute("""
                UPDATE shops
                SET clan_id = ?, owner_id = ?, is_for_sale = 0
                WHERE shop_id = ?
            """, (clan_id, buyer_id, shop_id))

            # 3. Registra transação na contabilidade da loja
            await db.execute("""
                INSERT INTO shop_transactions (shop_id, guild_id, type, amount, performed_by, description)
                VALUES (?, ?, 'purchase', ?, ?, ?)
            """, (shop_id, guild_id, price, buyer_id, f"Aquisição da propriedade pela Casa {clan_row['name']}"))

            await db.commit()
            return True

    async def transfer_shop_to_clan(self, shop_id: int, clan_id: Optional[int], owner_id: Optional[int] = None):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE shops
                SET clan_id = ?, owner_id = ?, is_for_sale = 0
                WHERE shop_id = ?
            """, (clan_id, owner_id, shop_id))
            await db.commit()

    async def transfer_shop_revenue_to_clan(
        self, shop_id: int, clan_id: int, amount: int, performed_by: int, guild_id: int
    ) -> bool:
        """Transfere fundos do caixa do comércio diretamente para a Tesouraria da Casa Nobre / Clã."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT balance, name FROM shops WHERE shop_id = ?", (shop_id,))
            shop = await cursor.fetchone()
            if not shop or shop["balance"] < amount:
                return False

            # 1. Debita do comércio
            await db.execute("UPDATE shops SET balance = balance - ? WHERE shop_id = ?", (amount, shop_id))

            # 2. Credita na tesouraria do Clã
            await db.execute("UPDATE clans SET treasury = treasury + ? WHERE clan_id = ?", (amount, clan_id))

            # 3. Registra transação da loja
            await db.execute("""
                INSERT INTO shop_transactions (shop_id, guild_id, type, amount, performed_by, description)
                VALUES (?, ?, 'withdrawal', ?, ?, 'Repasse de lucros para a Tesouraria da Casa Nobre')
            """, (shop_id, guild_id, amount, performed_by))

            await db.commit()
            return True

    async def add_shop_transaction(
        self, shop_id: int, guild_id: int, trans_type: str, amount: int, performed_by: int, description: str
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            # 1. Registra a movimentação
            cursor = await db.execute("""
                INSERT INTO shop_transactions (shop_id, guild_id, type, amount, performed_by, description)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (shop_id, guild_id, trans_type, amount, performed_by, description))
            trans_id = cursor.lastrowid

            # 2. Atualiza o saldo da loja (deposit / sale_revenue aumenta; withdrawal / salary_paid diminui)
            if trans_type in ("deposit", "sale_revenue"):
                delta = amount
            else:
                delta = -amount

            await db.execute("UPDATE shops SET balance = balance + ? WHERE shop_id = ?", (delta, shop_id))
            await db.commit()
            return trans_id

    async def get_shop_transactions(self, shop_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM shop_transactions
                WHERE shop_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (shop_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def delete_shop(self, shop_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("DELETE FROM shops WHERE shop_id = ?", (shop_id,))
            await db.commit()

    # ==========================================
    # MÉTODOS: TRABALHADORES REAIS (EMPLOYEES)
    # ==========================================
    async def hire_employee(
        self, shop_id: int, guild_id: int, user_id: int, job_title: str, salary: int = 0
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            # Reativa se já existia registro inativo ou insere novo
            cursor = await db.execute("""
                INSERT INTO shop_employees (shop_id, guild_id, user_id, job_title, salary, status)
                VALUES (?, ?, ?, ?, ?, 'active')
            """, (shop_id, guild_id, user_id, job_title, salary))
            await db.commit()
            return cursor.lastrowid

    async def get_employee(self, shop_id: int, user_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM shop_employees
                WHERE shop_id = ? AND user_id = ? AND status = 'active'
            """, (shop_id, user_id))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_shop_employees(self, shop_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM shop_employees
                WHERE shop_id = ? AND status = 'active'
                ORDER BY employee_id ASC
            """, (shop_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_user_employments(self, guild_id: int, user_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT e.*, s.name AS shop_name, s.category AS shop_category, s.owner_id
                FROM shop_employees e
                JOIN shops s ON e.shop_id = s.shop_id
                WHERE e.guild_id = ? AND e.user_id = ? AND e.status = 'active'
                ORDER BY e.employee_id ASC
            """, (guild_id, user_id))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def update_employee_job(
        self, shop_id: int, user_id: int, job_title: Optional[str] = None, salary: Optional[int] = None
    ):
        async with aiosqlite.connect(self.db_path) as db:
            if job_title is not None and salary is not None:
                await db.execute("""
                    UPDATE shop_employees SET job_title = ?, salary = ?
                    WHERE shop_id = ? AND user_id = ? AND status = 'active'
                """, (job_title, salary, shop_id, user_id))
            elif job_title is not None:
                await db.execute("""
                    UPDATE shop_employees SET job_title = ?
                    WHERE shop_id = ? AND user_id = ? AND status = 'active'
                """, (job_title, shop_id, user_id))
            elif salary is not None:
                await db.execute("""
                    UPDATE shop_employees SET salary = ?
                    WHERE shop_id = ? AND user_id = ? AND status = 'active'
                """, (salary, shop_id, user_id))
            await db.commit()

    async def fire_employee(self, shop_id: int, user_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE shop_employees SET status = 'fired'
                WHERE shop_id = ? AND user_id = ?
            """, (shop_id, user_id))
            await db.commit()

    async def pay_shop_employee(
        self, shop_id: int, guild_id: int, user_id: int, amount: int, paid_by: int, reason: str = "Salário"
    ) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            # 1. Verifica saldo da loja
            cursor = await db.execute("SELECT balance FROM shops WHERE shop_id = ?", (shop_id,))
            row = await cursor.fetchone()
            if not row or row[0] < amount:
                return False

            # 2. Debita da loja
            await db.execute("UPDATE shops SET balance = balance - ? WHERE shop_id = ?", (amount, shop_id))

            # 3. Registra transação
            await db.execute("""
                INSERT INTO shop_transactions (shop_id, guild_id, type, amount, performed_by, description)
                VALUES (?, ?, 'salary_paid', ?, ?, ?)
            """, (shop_id, guild_id, amount, paid_by, f"Pagamento a <@{user_id}>: {reason}"))

            # 4. Atualiza ganhos acumulados do funcionário
            await db.execute("""
                UPDATE shop_employees
                SET total_earned = total_earned + ?
                WHERE shop_id = ? AND user_id = ? AND status = 'active'
            """, (amount, shop_id, user_id))

            await db.commit()
            return True

    # ==========================================
    # MÉTODOS: REGISTRO DE PONTO / TRABALHO
    # ==========================================
    async def log_shop_work(
        self, shop_id: int, guild_id: int, user_id: int, work_type: str = "Jornada Padrão", notes: str = ""
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO shop_work_logs (shop_id, guild_id, user_id, work_type, notes)
                VALUES (?, ?, ?, ?, ?)
            """, (shop_id, guild_id, user_id, work_type, notes))
            log_id = cursor.lastrowid

            # Incrementa total_shifts do funcionário
            await db.execute("""
                UPDATE shop_employees
                SET total_shifts = total_shifts + 1
                WHERE shop_id = ? AND user_id = ? AND status = 'active'
            """, (shop_id, user_id))

            await db.commit()
            return log_id

    async def get_shop_work_logs(self, shop_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM shop_work_logs
                WHERE shop_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (shop_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    # ==========================================
    # MÉTODOS: PROFISSÕES & NÍVEIS DE MAESTRIA
    # ==========================================
    async def set_player_profession(self, user_id: int, guild_id: int, profession: str, category: str, char_name: str = ""):
        """Define a profissão única ativa do jogador (troca anterior caso exista)."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO member_professions (user_id, guild_id, char_name, profession, category)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    profession = excluded.profession,
                    category = excluded.category,
                    char_name = CASE WHEN excluded.char_name != '' THEN excluded.char_name ELSE member_professions.char_name END,
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, char_name, profession, category))
            await db.commit()

    async def set_player_level(self, user_id: int, guild_id: int, level: str):
        """Define o nível de maestria vinculado à profissão do jogador."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO member_professions (user_id, guild_id, level)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    level = excluded.level,
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, level))
            await db.commit()

    async def set_player_lore(self, user_id: int, guild_id: int, lore: str):
        """Define ou atualiza a história/lore do personagem."""
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO member_professions (user_id, guild_id, lore)
                VALUES (?, ?, ?)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    lore = excluded.lore,
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, lore))
            await db.commit()

    async def get_player_profession(self, user_id: int, guild_id: int) -> Optional[Dict[str, Any]]:
        """Retorna a ficha profissional completa do jogador."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM member_professions WHERE user_id = ? AND guild_id = ?
            """, (user_id, guild_id))
            row = await cursor.fetchone()
            return dict(row) if row else None

    # Métodos de compatibilidade
    async def set_member_profession(self, user_id: int, guild_id: int, prof_type: str, prof_name: str):
        cat = "Coleta" if prof_type == "gathering" else "Artesanato"
        await self.set_player_profession(user_id, guild_id, prof_name, cat)

    async def set_member_profession_level(self, user_id: int, guild_id: int, prof_type: str, level_name: str):
        await self.set_player_level(user_id, guild_id, level_name)

    async def set_member_both_levels(self, user_id: int, guild_id: int, level_name: str):
        await self.set_player_level(user_id, guild_id, level_name)

    async def get_member_professions(self, user_id: int, guild_id: int) -> Optional[Dict[str, Any]]:
        return await self.get_player_profession(user_id, guild_id)

    # ==========================================
    # MÉTODOS: MURAL DE PEDIDOS & ENCOMENDAS
    # ==========================================
    async def create_market_order(
        self, guild_id: int, requester_id: int, item_title: str,
        category: str = "Coleta", reward: str = "", deadline: str = "", details: str = "",
        channel_id: Optional[int] = None, message_id: Optional[int] = None
    ) -> int:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO market_orders (
                    guild_id, requester_id, item_title, category, reward, deadline, details, channel_id, message_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (guild_id, requester_id, item_title, category, reward, deadline, details, channel_id, message_id))
            await db.commit()
            return cursor.lastrowid

    async def get_market_order(self, order_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM market_orders WHERE order_id = ?", (order_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def get_open_market_orders(self, guild_id: int, limit: int = 15) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM market_orders
                WHERE guild_id = ? AND status IN ('open', 'in_progress')
                ORDER BY CASE status WHEN 'open' THEN 1 ELSE 2 END, created_at DESC
                LIMIT ?
            """, (guild_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def claim_market_order(self, order_id: int, user_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE market_orders
                SET status = 'in_progress', claimed_by = ?
                WHERE order_id = ? AND status = 'open'
            """, (user_id, order_id))
            await db.commit()
            return cursor.rowcount > 0

    async def complete_market_order(self, order_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE market_orders
                SET status = 'completed', completed_at = CURRENT_TIMESTAMP
                WHERE order_id = ? AND status IN ('open', 'in_progress')
            """, (order_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def cancel_market_order(self, order_id: int) -> bool:
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE market_orders
                SET status = 'cancelled'
                WHERE order_id = ? AND status IN ('open', 'in_progress')
            """, (order_id,))
            await db.commit()
            return cursor.rowcount > 0

    async def set_order_message_info(self, order_id: int, channel_id: int, message_id: int):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                UPDATE market_orders
                SET channel_id = ?, message_id = ?
                WHERE order_id = ?
            """, (channel_id, message_id, order_id))
            await db.commit()

    # ==========================================
    # MÉTODOS: RELATÓRIOS MILITARES (PRISÕES, PROCURADOS & DECRETOS)
    # ==========================================
    async def add_guard_arrest(
        self,
        guild_id: int,
        prisoner_name: str,
        crime: str,
        sentence: str,
        officer_id: int,
        notes: str = "",
        status: str = "Preso"
    ) -> int:
        """Registra uma nova prisão efetuada pela Guarda."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO guard_arrests (guild_id, prisoner_name, crime, sentence, officer_id, notes, status)
                VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (guild_id, prisoner_name, crime, sentence, officer_id, notes, status))
            await db.commit()
            return cursor.lastrowid

    async def get_guard_arrests(self, guild_id: int, limit: int = 15, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retorna os registros de prisões efetuadas."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if status:
                cursor = await db.execute("""
                    SELECT * FROM guard_arrests
                    WHERE guild_id = ? AND status = ?
                    ORDER BY arrest_id DESC LIMIT ?
                """, (guild_id, status, limit))
            else:
                cursor = await db.execute("""
                    SELECT * FROM guard_arrests
                    WHERE guild_id = ?
                    ORDER BY arrest_id DESC LIMIT ?
                """, (guild_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def update_arrest_status(self, arrest_id: int, status: str) -> bool:
        """Atualiza o status de uma prisão (ex: 'Liberado', 'Fiança Paga', 'Fugitivo')."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE guard_arrests
                SET status = ?
                WHERE arrest_id = ?
            """, (status, arrest_id))
            await db.commit()
            return cursor.rowcount > 0

    async def add_guard_wanted(
        self,
        guild_id: int,
        target_name: str,
        bounty: int,
        crimes: str,
        danger_level: str,
        reported_by: int
    ) -> int:
        """Adiciona um indivíduo ao Mural de Procurados de Riften."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                INSERT INTO guard_wanted (guild_id, target_name, bounty, crimes, danger_level, reported_by, status)
                VALUES (?, ?, ?, ?, ?, ?, 'Ativo')
            """, (guild_id, target_name, bounty, crimes, danger_level, reported_by))
            await db.commit()
            return cursor.lastrowid

    async def get_guard_wanted(self, guild_id: int, status: Optional[str] = None) -> List[Dict[str, Any]]:
        """Retorna os foragidos registrados no Mural de Procurados."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            if status:
                cursor = await db.execute("""
                    SELECT * FROM guard_wanted
                    WHERE guild_id = ? AND status = ?
                    ORDER BY wanted_id DESC
                """, (guild_id, status))
            else:
                cursor = await db.execute("""
                    SELECT * FROM guard_wanted
                    WHERE guild_id = ?
                    ORDER BY wanted_id DESC
                """, (guild_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def update_wanted_status(self, wanted_id: int, status: str) -> bool:
        """Atualiza o status de um procurado ('Capturado', 'Eliminado', 'Ativo')."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("""
                UPDATE guard_wanted
                SET status = ?
                WHERE wanted_id = ?
            """, (status, wanted_id))
            await db.commit()
            return cursor.rowcount > 0

    async def add_guard_decree(self, guild_id: int, title: str, content: str, author_id: int) -> int:
        """Emite um novo Decreto Oficial do Lorde Comandante."""
        async with aiosqlite.connect(self.db_path) as db:
            # Pega o próximo número sequencial de decreto para o servidor
            cursor = await db.execute("SELECT COALESCE(MAX(decree_number), 0) + 1 FROM guard_decrees WHERE guild_id = ?", (guild_id,))
            next_num = (await cursor.fetchone())[0]

            cursor = await db.execute("""
                INSERT INTO guard_decrees (guild_id, decree_number, title, content, author_id)
                VALUES (?, ?, ?, ?, ?)
            """, (guild_id, next_num, title, content, author_id))
            await db.commit()
            return next_num

    async def get_guard_decrees(self, guild_id: int, limit: int = 10) -> List[Dict[str, Any]]:
        """Retorna os decretos e editais militares vigentes."""
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT * FROM guard_decrees
                WHERE guild_id = ?
                ORDER BY decree_number DESC LIMIT ?
            """, (guild_id, limit))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

    async def get_guard_reports_stats(self, guild_id: int) -> Dict[str, int]:
        """Estatísticas consolidadas de Prisões, Procurados e Decretos."""
        async with aiosqlite.connect(self.db_path) as db:
            cursor = await db.execute("SELECT COUNT(*) FROM guard_arrests WHERE guild_id = ? AND status = 'Preso'", (guild_id,))
            active_arrests = (await cursor.fetchone())[0]

            cursor = await db.execute("SELECT COUNT(*) FROM guard_arrests WHERE guild_id = ?", (guild_id,))
            total_arrests = (await cursor.fetchone())[0]

            cursor = await db.execute("SELECT COUNT(*) FROM guard_wanted WHERE guild_id = ? AND status = 'Ativo'", (guild_id,))
            active_wanted = (await cursor.fetchone())[0]

            cursor = await db.execute("SELECT COUNT(*) FROM guard_decrees WHERE guild_id = ?", (guild_id,))
            total_decrees = (await cursor.fetchone())[0]

            return {
                "active_arrests": active_arrests,
                "total_arrests": total_arrests,
                "active_wanted": active_wanted,
                "total_decrees": total_decrees
            }


# Instância global do banco de dados
db = Database()
