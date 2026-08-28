"""
Gerenciador de Banco de Dados assíncrono usando aiosqlite.
"""

import aiosqlite
from typing import Optional, List, Dict, Any
from pathlib import Path
from config import DATABASE_PATH


class Database:
    def __init__(self, db_path: Path = DATABASE_PATH):
        self.db_path = db_path

    async def init_db(self):
        """Inicializa as tabelas do banco de dados caso não existam."""
        self.db_path.parent.mkdir(parents=True, exist_ok=True)

        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("PRAGMA foreign_keys = ON;")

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
                "role_capitao_id", "guard_requests_channel_id"
            ]:
                try:
                    await db.execute(f"ALTER TABLE guild_settings ADD COLUMN {col} INTEGER;")
                except Exception:
                    pass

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
                    notes TEXT DEFAULT '',
                    PRIMARY KEY (user_id, guild_id)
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
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    PRIMARY KEY (user_id, guild_id)
                );
            """)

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

            await db.commit()

    # ==========================================
    # MÉTODOS: GUILD SETTINGS
    # ==========================================
    async def get_guild_settings(self, guild_id: int) -> Optional[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("SELECT * FROM guild_settings WHERE guild_id = ?", (guild_id,))
            row = await cursor.fetchone()
            return dict(row) if row else None

    async def update_guild_setting(self, guild_id: int, key: str, value: Any):
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute("""
                INSERT INTO guild_settings (guild_id, {key})
                VALUES (?, ?)
                ON CONFLICT(guild_id) DO UPDATE SET {key} = excluded.{key};
            """.format(key=key), (guild_id, value))
            await db.commit()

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

    async def get_event_attendees(self, event_id: int) -> List[Dict[str, Any]]:
        async with aiosqlite.connect(self.db_path) as db:
            db.row_factory = aiosqlite.Row
            cursor = await db.execute("""
                SELECT user_id, status FROM event_attendance WHERE event_id = ?
            """, (event_id,))
            rows = await cursor.fetchall()
            return [dict(r) for r in rows]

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
        self, user_id: int, guild_id: int, prof_type: Literal["gathering", "crafting"], prof_name: str
    ):
        col = "gathering_prof" if prof_type == "gathering" else "crafting_prof"
        async with aiosqlite.connect(self.db_path) as db:
            await db.execute(f"""
                INSERT INTO member_professions (user_id, guild_id, {col}, updated_at)
                VALUES (?, ?, ?, CURRENT_TIMESTAMP)
                ON CONFLICT(user_id, guild_id) DO UPDATE SET
                    {col} = excluded.{col},
                    updated_at = CURRENT_TIMESTAMP;
            """, (user_id, guild_id, prof_name))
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


# Instância global do banco de dados
db = Database()
