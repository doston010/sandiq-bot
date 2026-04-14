import telebot
from telebot import types
import sqlite3
import random
from datetime import datetime, date
import requests
import json
import re

# Bot token
BOT_TOKEN = "8565281552:AAG8J9_jjiaAazbYBCU5oCNvCfEm6Z1xDns"
bot = telebot.TeleBot(BOT_TOKEN)

# Admin ID
ADMIN_ID = 7957774091

# Konfiguratsiyalar
KANAL_USERNAME = "@sovnuni_isbot"  # Isbot kanali

# Database yaratish
def init_db():
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    # Foydalanuvchilar jadvali
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            first_name TEXT,
            balance INTEGER DEFAULT 0,
            card_number TEXT DEFAULT NULL,
            card_owner TEXT DEFAULT NULL,
            referrals INTEGER DEFAULT 0,
            invite_count INTEGER DEFAULT 0,
            boxes_opened_today INTEGER DEFAULT 0,
            last_boxes_date TEXT DEFAULT NULL,
            bonus_claimed_date TEXT DEFAULT NULL,
            referred_by INTEGER DEFAULT NULL,
            joined_date TEXT DEFAULT NULL
        )
    ''')

    # Majburiy kanallar jadvali
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS channels (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_username TEXT UNIQUE,
            channel_link TEXT,
            added_date TEXT
        )
    ''')

    # Quti ochish tarixi
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS box_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            box_number INTEGER,
            date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
    ''')

    # Bonus tarixi
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS bonus_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
    ''')

    # Pul chiqarish so'rovlari
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS withdrawals (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            amount INTEGER,
            card_number TEXT,
            card_owner TEXT,
            status TEXT DEFAULT 'pending',
            created_date TEXT,
            FOREIGN KEY(user_id) REFERENCES users(user_id)
        )
    ''')

    conn.commit()
    conn.close()

# Kanallarni olish
def get_channels():
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT channel_username, channel_link FROM channels")
    channels = cursor.fetchall()
    conn.close()
    return channels

# Kanal qo'shish
def add_channel(username, link):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    try:
        cursor.execute('''
            INSERT INTO channels (channel_username, channel_link, added_date)
            VALUES (?, ?, ?)
        ''', (username, link, date.today().isoformat()))
        conn.commit()
        result = True
    except sqlite3.IntegrityError:
        result = False
    conn.close()
    return result

# Kanal o'chirish
def remove_channel(username):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("DELETE FROM channels WHERE channel_username = ?", (username,))
    conn.commit()
    conn.close()

# Foydalanuvchini olish yoki yaratish
def get_or_create_user(user_id, username=None, first_name=None, referred_by=None):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
    user = cursor.fetchone()

    if not user:
        cursor.execute('''
            INSERT INTO users (user_id, username, first_name, referred_by, joined_date)
            VALUES (?, ?, ?, ?, ?)
        ''', (user_id, username, first_name, referred_by, date.today().isoformat()))

        # Agar referral bo'lsa, referrarga pul qo'shish
        if referred_by:
            cursor.execute("SELECT balance, referrals FROM users WHERE user_id = ?", (referred_by,))
            ref_user = cursor.fetchone()
            if ref_user:
                new_balance = ref_user[0] + 4000
                new_referrals = ref_user[1] + 1
                cursor.execute('''
                    UPDATE users SET balance = ?, referrals = ? WHERE user_id = ?
                ''', (new_balance, new_referrals, referred_by))

        conn.commit()
        cursor.execute("SELECT * FROM users WHERE user_id = ?", (user_id,))
        user = cursor.fetchone()

    conn.close()
    return user

# Foydalanuvchi balansini yangilash
def update_balance(user_id, amount):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

# Kunlik qutilarni reset qilish
def check_reset_boxes(user_id):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT last_boxes_date, boxes_opened_today FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    if result:
        last_date = result[0]
        current_date = date.today().isoformat()

        if last_date != current_date:
            cursor.execute("UPDATE users SET boxes_opened_today = 0, last_boxes_date = ? WHERE user_id = ?",
                          (current_date, user_id))
            conn.commit()

    conn.close()

# Quti ochish
def open_box(user_id, box_number):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT boxes_opened_today FROM users WHERE user_id = ?", (user_id,))
    boxes_opened = cursor.fetchone()[0]

    if boxes_opened >= 3:
        conn.close()
        return None, "Kunlik limitga yetdingiz! Ertaga yana oching 🎁"

    # Random summa (100 dan 100,000 gacha)
    amount = random.choices(
        population=[random.randint(100, 500), random.randint(500, 2000), random.randint(2000, 10000),
                   random.randint(10000, 50000), random.randint(50000, 100000)],
        weights=[40, 30, 20, 8, 2],
        k=1
    )[0]

    # Balansga qo'shish
    cursor.execute("UPDATE users SET balance = balance + ?, boxes_opened_today = boxes_opened_today + 1 WHERE user_id = ?",
                  (amount, user_id))

    # Tarixga yozish
    cursor.execute('''
        INSERT INTO box_history (user_id, amount, box_number, date)
        VALUES (?, ?, ?, ?)
    ''', (user_id, amount, box_number, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    conn.commit()
    conn.close()

    return amount, None

# Bonus olish
def claim_bonus(user_id):
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()

    cursor.execute("SELECT bonus_claimed_date FROM users WHERE user_id = ?", (user_id,))
    result = cursor.fetchone()

    current_date = date.today().isoformat()

    if result and result[0] == current_date:
        conn.close()
        return None, "Bugun bonusni oldingiz! Ertaga yana kelng 🎉"

    # Bonus summasi (22,000 dan 30,000 gacha)
    bonus_amount = random.randint(22000, 30000)

    cursor.execute("UPDATE users SET balance = balance + ?, bonus_claimed_date = ? WHERE user_id = ?",
                  (bonus_amount, current_date, user_id))

    cursor.execute('''
        INSERT INTO bonus_history (user_id, amount, date)
        VALUES (?, ?, ?)
    ''', (user_id, bonus_amount, current_date))

    conn.commit()
    conn.close()

    return bonus_amount, None

# Karta egasini olish - Click/Payme API ishlatiladi
def get_card_owner(card_number):
    """
    Karta egasini olish uchun:
    
    1. CLICK API - rasmiy shartnoma kerak
       https://my.click.uz/api/check-card
    
    2. PAYME API - rasmiy shartnoma kerak
       https://checkout.paycom.uz
    
    3. UZCARD API - rasmiy shartnoma kerak
    
    HOZIRCHA: Demo rejimda ishlaymiz
    Karta raqamining birinchi 4 raqamiga qarab bankni aniqlaymiz
    va foydalanuvchidan ismini so'raymiz
    """
    
    # Bankni aniqlash
    prefix = card_number[:4]
    
    bank_info = {
        "8600": "Humo",
        "9860": "Humo",
        "5614": "UzCard",
        "8400": "UzCard",
        "4278": "Visa",
        "5241": "MasterCard",
    }
    
    bank = bank_info.get(prefix, "Noma'lum")
    
    # Demo: ismni keyinroq admin tasdiqlaydi
    return f"{bank} karta (tasdiqlash kerak)"

# Kanallarga obunani tekshirish
def check_subscription(user_id):
    """Foydalanuvchi kanallarga obuna bo'lganligini tekshirish"""
    channels = get_channels()
    
    if not channels:
        return True, None
    
    for channel in channels:
        username = channel[0]
        try:
            member = bot.get_chat_member(username, user_id)
            if member.status in ['left', 'kicked']:
                return False, {"username": username, "link": channel[1]}
        except Exception as e:
            print(f"Kanallarni tekshirishda xatolik: {e}")
            return False, {"username": username, "link": channel[1]}
    return True, None

# Inline keyboard yaratish
def main_menu_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)

    btn1 = types.InlineKeyboardButton("🎁 Qutini ochish", callback_data="open_boxes")
    btn2 = types.InlineKeyboardButton("💵 Meni hisobim", callback_data="my_account")
    btn3 = types.InlineKeyboardButton("🎉 Bonus olish", callback_data="claim_bonus")
    btn4 = types.InlineKeyboardButton("👥 Do'stlarni taklif qilish", callback_data="invite_friends")

    markup.add(btn1)
    markup.row(btn2, btn3)
    markup.add(btn4)

    return markup

def account_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)

    btn1 = types.InlineKeyboardButton("💳 Hamyon kiritish", callback_data="enter_wallet")
    btn2 = types.InlineKeyboardButton("💸 Pul chiqarish", callback_data="withdraw")

    markup.add(btn1, btn2)

    return markup

def boxes_keyboard():
    """3x3 qutilar"""
    markup = types.InlineKeyboardMarkup(row_width=3)

    boxes = []
    for i in range(1, 10):
        boxes.append(types.InlineKeyboardButton(f"🎁 {i}", callback_data=f"box_{i}"))

    markup.add(*boxes)

    # Orqaga tugmasi
    back_btn = types.InlineKeyboardButton("◀️ Orqaga", callback_data="back_to_menu")
    markup.add(back_btn)

    return markup

def admin_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    btn1 = types.InlineKeyboardButton("📊 Statistika", callback_data="admin_stats")
    btn2 = types.InlineKeyboardButton("📢 Kanallar", callback_data="admin_channels")
    btn3 = types.InlineKeyboardButton("💸 Pul chiqarish", callback_data="admin_withdrawals")
    btn4 = types.InlineKeyboardButton("👥 Foydalanuvchilar", callback_data="admin_users")
    btn5 = types.InlineKeyboardButton("📨 Xabar yuborish", callback_data="admin_broadcast")
    btn6 = types.InlineKeyboardButton("⚙️ Sozlamalar", callback_data="admin_settings")
    
    markup.add(btn1, btn2)
    markup.add(btn3, btn4)
    markup.add(btn5, btn6)
    
    return markup

def admin_channels_keyboard():
    markup = types.InlineKeyboardMarkup(row_width=1)
    
    btn1 = types.InlineKeyboardButton("➕ Kanal qo'shish", callback_data="admin_add_channel")
    btn2 = types.InlineKeyboardButton("📋 Kanallar ro'yxati", callback_data="admin_list_channels")
    btn3 = types.InlineKeyboardButton("◀️ Orqaga", callback_data="back_to_admin")
    
    markup.add(btn1, btn2, btn3)
    
    return markup

# Start komanda
@bot.message_handler(commands=["start"])
def start(message):
    user_id = message.from_user.id
    username = message.from_user.username
    first_name = message.from_user.first_name

    # Admin uchun
    if user_id == ADMIN_ID:
        bot.send_message(user_id, "🔐 <b>Admin Panel</b>\n\nXush kelibsiz, Admin!", 
                        reply_markup=admin_keyboard(), parse_mode="HTML")
        return

    # Referral linkni tekshirish
    referred_by = None
    if message.text.startswith("/start "):
        try:
            referred_by = int(message.text.split()[1])
        except:
            pass

    user = get_or_create_user(user_id, username, first_name, referred_by)

    # Kanallarga obunani tekshirish
    is_subscribed, channel = check_subscription(user_id)

    if not is_subscribed:
        markup = types.InlineKeyboardMarkup(row_width=1)
        channels = get_channels()
        for ch in channels:
            markup.add(types.InlineKeyboardButton(f"📢 {ch[0].replace('@', '')}", url=ch[1]))
        markup.add(types.InlineKeyboardButton("✅ Obuna bo'ldim", callback_data="check_sub"))

        bot.send_message(
            user_id,
            "👋 Assalomu alaykum!\n\n"
            "📢 <b>BOT ISHLASHI UCHUN KANALLARGA OBUNA BO'LING!</b>\n\n"
            "Kanallarga obuna bo'lmaguningizcha bot ishlamaydi.",
            reply_markup=markup,
            parse_mode="HTML"
        )
        return

    welcome_text = f"""
👋 <b>Assalomu alaykum, {first_name}!</b>

🎁 Qutini oching va pul yuting!
💰 Kuniga 3 ta quti ochish mumkin
🎁 Har bir qutida 100 dan 100,000 so'mgacha

💵 Balansingiz: {user[3]:,} so'm
👥 Takliflar soni: {user[6]} ta
"""

    bot.send_message(user_id, welcome_text, reply_markup=main_menu_keyboard(), parse_mode="HTML")

# Admin komandasi
@bot.message_handler(commands=["admin"])
def admin_command(message):
    user_id = message.from_user.id
    
    if user_id != ADMIN_ID:
        bot.send_message(user_id, "❌ Sizda admin huquqi yo'q!")
        return
    
    bot.send_message(user_id, "🔐 <b>Admin Panel</b>\n\nBoshqarish bo'limini tanlang:", 
                    reply_markup=admin_keyboard(), parse_mode="HTML")

# Callback query handler
@bot.callback_query_handler(func=lambda call: True)
def callback_handler(call):
    user_id = call.from_user.id
    
    # Admin callback'lar
    if user_id == ADMIN_ID:
        handle_admin_callback(call)
        return

    # Obunani tekshirish
    if call.data == "check_sub":
        is_subscribed, channel = check_subscription(user_id)

        if is_subscribed:
            user = get_or_create_user(user_id, call.from_user.username, call.from_user.first_name)
            bot.answer_callback_query(call.id, "✅ Rahmat! Endi botdan foydalaning!")

            welcome_text = f"""
👋 <b>Assalomu alaykum!</b>

🎁 Qutini oching va pul yuting!
💰 Kuniga 3 ta quti ochish mumkin
🎁 Har bir qutida 100 dan 100,000 so'mgacha

💵 Balansingiz: {user[3]:,} so'm
"""
            bot.edit_message_text(welcome_text, user_id, call.message.message_id,
                                 reply_markup=main_menu_keyboard(), parse_mode="HTML")
        else:
            bot.answer_callback_query(call.id, "❌ Avval kanallarga obuna bo'ling!", show_alert=True)

    # Asosiy menyu
    elif call.data == "open_boxes":
        check_reset_boxes(user_id)
        bot.edit_message_text(
            "🎁 <b>Qutini oching!</b>\n\n"
            "Kuniga 3 ta quti ochishingiz mumkin.\n"
            "Har bir qutida 100 - 100,000 so'mgacha!",
            user_id, call.message.message_id,
            reply_markup=boxes_keyboard(),
            parse_mode="HTML"
        )

    elif call.data == "my_account":
        user = get_or_create_user(user_id)

        card_display = f"{user[4][:4]} **** **** {user[4][-4:]}" if user[4] else "Kiritilmagan"

        account_text = f"""
🗄 <b>Ma'lumotlar:</b> {user_id}

💰 Sizni hisobingiz: {user[3]:,} so'm
📦 Imkoniyatlar: 0 ta
👥 Takliflar soni: {user[6]} ta
💳 Hamyoningiz: {card_display}
👤 Hamyon egasi: {user[5] if user[5] else "Yo'q"}

📄 To'lovlar kanali: {KANAL_USERNAME}
Barcha to'lovlarni ushbu kanalda ko'rishingiz mumkin.
"""
        bot.edit_message_text(account_text, user_id, call.message.message_id,
                             reply_markup=account_keyboard(), parse_mode="HTML")

    elif call.data == "claim_bonus":
        bonus, error = claim_bonus(user_id)

        if error:
            bot.answer_callback_query(call.id, error, show_alert=True)
        else:
            user = get_or_create_user(user_id)
            bot.answer_callback_query(call.id, f"🎉 {bonus:,} so'm bonus oldingiz!", show_alert=True)
            bot.edit_message_text(
                f"🎉 <b>Tabriklaymiz!</b>\n\nSiz {bonus:,} so'm bonus oldingiz!\n\n💰 Hozirgi balans: {user[3]:,} so'm",
                user_id, call.message.message_id,
                reply_markup=main_menu_keyboard(),
                parse_mode="HTML"
            )

    elif call.data == "invite_friends":
        invite_link = f"https://t.me/{bot.get_me().username}?start={user_id}"

        invite_text = f"""
👥 <b>Do'stlarni taklif qiling!</b>

💰 Har bir do'stingiz uchun <b>4,000 so'm</b> bonus oling!

📎 Sizning taklif linkingiz:
<code>{invite_link}</code>

📊 Siz hozirgacha <b>{get_or_create_user(user_id)[6]}</b> ta do'stingizni taklif qildingiz!

💡 Linkni nusxalab do'stlaringizga yuboring!
"""
        bot.edit_message_text(invite_text, user_id, call.message.message_id,
                             reply_markup=main_menu_keyboard(), parse_mode="HTML")

    elif call.data == "enter_wallet":
        msg = bot.edit_message_text(
            "💳 <b>Hamyon kiritish</b>\n\n"
            "Humo/Uzcard karta raqamingizni kiriting:\n"
            "(masalan: 8600123456789012)",
            user_id, call.message.message_id,
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, process_card_number)

    elif call.data == "withdraw":
        user = get_or_create_user(user_id)

        if user[6] < 10:
            bot.answer_callback_query(call.id,
                f"❌ Pul chiqarish uchun kamida 10 ta odam taklif qilishingiz kerak!\n"
                f"Siz hozirgacha {user[6]} ta taklif qildingiz.",
                show_alert=True)
        elif not user[4]:
            bot.answer_callback_query(call.id, "❌ Avval hamyon kiriting!", show_alert=True)
        elif user[3] < 10000:
            bot.answer_callback_query(call.id, "❌ Minimal chiqarish summasi: 10,000 so'm", show_alert=True)
        else:
            msg = bot.edit_message_text(
                f"💸 <b>Pul chiqarish</b>\n\n"
                f"💰 Balansingiz: {user[3]:,} so'm\n"
                f"💳 Karta: {user[4][:4]} **** **** {user[4][-4:]}\n\n"
                f"Qancha summa chiqarmoqchisiz?\n"
                f"(Minimal: 10,000 so'm)",
                user_id, call.message.message_id,
                parse_mode="HTML"
            )
            bot.register_next_step_handler(msg, process_withdrawal)

    elif call.data.startswith("box_"):
        box_number = int(call.data.split("_")[1])

        amount, error = open_box(user_id, box_number)

        if error:
            bot.answer_callback_query(call.id, error, show_alert=True)
        else:
            user = get_or_create_user(user_id)
            remaining = 3 - user[7]

            bot.answer_callback_query(call.id, f"🎉 {amount:,} so'm yutdingiz!", show_alert=True)

            box_text = f"""
🎉 <b>Tabriklaymiz!</b>

🎁 Siz {amount:,} so'm yutdingiz!

💰 Hozirgi balans: {user[3]:,} so'm
📦 Qoldi: {remaining} ta quti
"""
            bot.edit_message_text(box_text, user_id, call.message.message_id,
                                 reply_markup=main_menu_keyboard(), parse_mode="HTML")

    elif call.data == "back_to_menu":
        user = get_or_create_user(user_id)

        welcome_text = f"""
👋 <b>Asosiy menyu</b>

💵 Balansingiz: {user[3]:,} so'm
👥 Takliflar soni: {user[6]} ta
"""
        bot.edit_message_text(welcome_text, user_id, call.message.message_id,
                             reply_markup=main_menu_keyboard(), parse_mode="HTML")

# Admin callback handler
def handle_admin_callback(call):
    user_id = call.from_user.id
    
    if call.data == "admin_stats":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        
        cursor.execute("SELECT COUNT(*) FROM users")
        total_users = cursor.fetchone()[0]
        
        cursor.execute("SELECT SUM(balance) FROM users")
        total_balance = cursor.fetchone()[0] or 0
        
        cursor.execute("SELECT COUNT(*) FROM withdrawals WHERE status = 'pending'")
        pending_withdrawals = cursor.fetchone()[0]
        
        cursor.execute("SELECT COUNT(*) FROM channels")
        total_channels = cursor.fetchone()[0]
        
        conn.close()
        
        stats_text = f"""
📊 <b>Bot Statistikasi</b>

👥 Jami foydalanuvchilar: {total_users}
💰 Jami balans: {total_balance:,} so'm
⏳ Kutayotgan to'lovlar: {pending_withdrawals}
📢 Majburiy kanallar: {total_channels}
"""
        bot.edit_message_text(stats_text, user_id, call.message.message_id, 
                             reply_markup=admin_keyboard(), parse_mode="HTML")
    
    elif call.data == "admin_channels":
        bot.edit_message_text(
            "📢 <b>Kanallar boshqaruvi</b>\n\n"
            "Kanal qo'shish yoki ro'yxatni ko'ring:",
            user_id, call.message.message_id,
            reply_markup=admin_channels_keyboard(),
            parse_mode="HTML"
        )
    
    elif call.data == "admin_add_channel":
        msg = bot.edit_message_text(
            "📢 <b>Kanal qo'shish</b>\n\n"
            "Kanal username'ini kiriting (@ bilan):\n"
            "(masalan: @kanal_nomi)",
            user_id, call.message.message_id,
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, admin_add_channel_step1)
    
    elif call.data == "admin_list_channels":
        channels = get_channels()
        
        if not channels:
            text = "📢 Hozircha kanal qo'shilmagan!"
        else:
            text = "📢 <b>Majburiy kanallar:</b>\n\n"
            for i, ch in enumerate(channels, 1):
                text += f"{i}. {ch[0]}\n"
            
            text += "\n📋 Jami: {} ta kanal".format(len(channels))
        
        bot.edit_message_text(text, user_id, call.message.message_id,
                             reply_markup=admin_channels_keyboard(), parse_mode="HTML")
    
    elif call.data == "admin_withdrawals":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM withdrawals WHERE status = 'pending' ORDER BY created_date DESC LIMIT 10")
        withdrawals = cursor.fetchall()
        
        conn.close()
        
        if not withdrawals:
            text = "💸 <b>Hozircha kutilayotgan to'lovlar yo'q</b>"
        else:
            text = "💸 <b>Kutilayotgan to'lovlar:</b>\n\n"
            for w in withdrawals:
                text += f"""
👤 ID: {w[1]}
💰 Summa: {w[2]:,} so'm
💳 Karta: {w[3]}
👤 Egasi: {w[4]}
📅 Sana: {w[6]}
─────────────────
"""
            text += "\n✅ Tasdiqlash uchun: /approve <ID>"
            text += "\n❌ Rad etish uchun: /reject <ID>"
        
        bot.edit_message_text(text, user_id, call.message.message_id,
                             reply_markup=admin_keyboard(), parse_mode="HTML")
    
    elif call.data == "admin_users":
        conn = sqlite3.connect("bot_database.db")
        cursor = conn.cursor()
        
        cursor.execute("SELECT user_id, first_name, balance, referrals FROM users ORDER BY balance DESC LIMIT 10")
        top_users = cursor.fetchall()
        
        cursor.execute("SELECT COUNT(*) FROM users")
        total = cursor.fetchone()[0]
        
        conn.close()
        
        text = f"👥 <b>Top foydalanuvchilar</b> (jami: {total})\n\n"
        for i, u in enumerate(top_users, 1):
            text += f"{i}. {u[1]} | 💰 {u[2]:,} so'm | 👥 {u[3]} ta\n"
        
        bot.edit_message_text(text, user_id, call.message.message_id,
                             reply_markup=admin_keyboard(), parse_mode="HTML")
    
    elif call.data == "admin_broadcast":
        msg = bot.edit_message_text(
            "📨 <b>Xabar yuborish</b>\n\n"
            "Barcha foydalanuvchilarga yuboriladigan xabarni yozing:",
            user_id, call.message.message_id,
            parse_mode="HTML"
        )
        bot.register_next_step_handler(msg, admin_broadcast_message)
    
    elif call.data == "admin_settings":
        text = """
⚙️ <b>Sozlamalar</b>

📌 Joriy sozlamalar:
• Admin ID: {}
• Isbot kanali: {}
• Taklif bonusi: 4,000 so'm
• Kunlik quti limiti: 3 ta
• Minimal chiqarish: 10,000 so'm
• Minimal takliflar: 10 ta
""".format(ADMIN_ID, KANAL_USERNAME)
        
        bot.edit_message_text(text, user_id, call.message.message_id,
                             reply_markup=admin_keyboard(), parse_mode="HTML")
    
    elif call.data == "back_to_admin":
        bot.edit_message_text(
            "🔐 <b>Admin Panel</b>\n\nBoshqarish bo'limini tanlang:",
            user_id, call.message.message_id,
            reply_markup=admin_keyboard(),
            parse_mode="HTML"
        )

# Admin: Kanal qo'shish (1-qadam)
def admin_add_channel_step1(message):
    user_id = message.from_user.id
    if user_id != ADMIN_ID:
        return
    
    username = message.text.strip()
    if not username.startswith("@"):
        bot.send_message(user_id, "❌ Username @ bilan boshlanishi kerak!")
        return
    
    # Link yaratish
    link = f"https://t.me/{username.replace('@', '')}"
    
    # Bazaga saqlash
    if add_channel(username, link):
        bot.send_message(user_id, f"✅ Kanal qo'shildi: {username}\n\nYana kanal qo'shish uchun: /admin")
    else:
        bot.send_message(user_id, "❌ Bu kanal allaqachon qo'shilgan!")

# Admin: Xabar yuborish
def admin_broadcast_message(message):
    user_id = message.from_user.id
    if user_id != ADMIN_ID:
        return
    
    text = message.text
    
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT user_id FROM users")
    users = cursor.fetchall()
    conn.close()
    
    sent = 0
    for u in users:
        try:
            bot.send_message(u[0], f"📨 <b>Admin xabari:</b>\n\n{text}", parse_mode="HTML")
            sent += 1
        except:
            pass
    
    bot.send_message(user_id, f"✅ Xabar {sent} ta foydalanuvchiga yuborildi!")

# Karta raqamini qabul qilish
def process_card_number(message):
    user_id = message.from_user.id
    card_number = message.text.strip().replace(" ", "")

    if not card_number.isdigit() or len(card_number) != 16:
        bot.send_message(user_id, "❌ Noto'g'ri karta raqami! 16 raqamli karta kiriting.")
        return

    # Karta egasini olish
    card_info = get_card_owner(card_number)
    
    # Foydalanuvchidan ismni so'rash
    bot.send_message(user_id, f"📝 Karta: {card_number[:4]} **** **** {card_number[-4:]}\n\nKarta egasining ismini kiriting (masalan: SITORA S.):")
    
    # Vaqtinchalik saqlash
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("UPDATE users SET card_number = ? WHERE user_id = ?", (card_number, user_id))
    conn.commit()
    conn.close()
    
    msg = bot.send_message(user_id, "⏳ Ismni kuting...")
    bot.register_next_step_handler(msg, process_card_owner_name)

def process_card_owner_name(message):
    user_id = message.from_user.id
    card_owner = message.text.strip().upper()
    
    # Bazaga saqlash
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute("SELECT card_number FROM users WHERE user_id = ?", (user_id,))
    card_number = cursor.fetchone()[0]
    cursor.execute("UPDATE users SET card_owner = ? WHERE user_id = ?", (card_owner, user_id))
    conn.commit()
    conn.close()

    bot.send_message(
        user_id,
        f"✅ <b>Hamyon muvaffaqiyatli kiritildi!</b>\n\n"
        f"💳 Karta: {card_number[:4]} **** **** {card_number[-4:]}\n"
        f"👤 Egasi: {card_owner}\n\n"
        f"Endi pul chiqarishingiz mumkin!",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard()
    )

# Pul chiqarishni qabul qilish
def process_withdrawal(message):
    user_id = message.from_user.id

    try:
        amount = int(message.text.strip().replace(",", "").replace(" ", ""))
    except:
        bot.send_message(user_id, "❌ Noto'g'ri summa! Faqat raqam kiriting.")
        return

    user = get_or_create_user(user_id)

    if amount < 10000:
        bot.send_message(user_id, "❌ Minimal chiqarish summasi: 10,000 so'm")
        return

    if amount > user[3]:
        bot.send_message(user_id, f"❌ Yetarli mablag' yo'q! Balansingiz: {user[3]:,} so'm")
        return

    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    cursor.execute('''
        INSERT INTO withdrawals (user_id, amount, card_number, card_owner, created_date)
        VALUES (?, ?, ?, ?, ?)
    ''', (user_id, amount, user[4], user[5], datetime.now().strftime("%Y-%m-%d %H:%M:%S")))

    cursor.execute("UPDATE users SET balance = balance - ? WHERE user_id = ?", (amount, user_id))
    conn.commit()
    conn.close()

    bot.send_message(
        user_id,
        f"✅ <b>Pul chiqarish so'rovi qabul qilindi!</b>\n\n"
        f"💰 Summa: {amount:,} so'm\n"
        f"💳 Karta: {user[4][:4]} **** **** {user[4][-4:]}\n\n"
        f"⏳ To'lov 24 soat ichida amalga oshiriladi.\n"
        f"📄 Natijani {KANAL_USERNAME} kanalida kuzating!",
        parse_mode="HTML",
        reply_markup=main_menu_keyboard()
    )

# Admin: To'lovni tasdiqlash
@bot.message_handler(commands=["approve", "reject"])
def admin_withdrawal_action(message):
    user_id = message.from_user.id
    if user_id != ADMIN_ID:
        return
    
    parts = message.text.split()
    if len(parts) != 2:
        bot.send_message(user_id, "❌ Format: /approve <ID> yoki /reject <ID>")
        return
    
    try:
        withdrawal_id = int(parts[1])
    except:
        bot.send_message(user_id, "❌ Noto'g'ri ID!")
        return
    
    conn = sqlite3.connect("bot_database.db")
    cursor = conn.cursor()
    
    cursor.execute("SELECT * FROM withdrawals WHERE id = ?", (withdrawal_id,))
    withdrawal = cursor.fetchone()
    
    if not withdrawal:
        bot.send_message(user_id, "❌ To'lov topilmadi!")
        conn.close()
        return
    
    status = "approved" if "/approve" in message.text else "rejected"
    cursor.execute("UPDATE withdrawals SET status = ? WHERE id = ?", (status, withdrawal_id))
    
    if status == "rejected":
        # Pulni qaytarish
        cursor.execute("UPDATE users SET balance = balance + ? WHERE user_id = ?", 
                      (withdrawal[2], withdrawal[1]))
    
    conn.commit()
    conn.close()
    
    # Foydalanuvchiga xabar
    status_text = "✅ tasdiqlandi" if status == "approved" else "❌ rad etildi"
    try:
        bot.send_message(withdrawal[1], f"💸 Pul chiqarish so'rovi {status_text}!\n\nSumma: {withdrawal[2]:,} so'm")
    except:
        pass
    
    bot.send_message(user_id, f"✅ To'lov #{withdrawal_id} {status_text}!")

# Har qanday xabar uchun main menyu ko'rsatish
@bot.message_handler(func=lambda message: True)
def handle_all_messages(message):
    user_id = message.from_user.id
    
    if user_id == ADMIN_ID:
        return
    
    user = get_or_create_user(user_id)

    bot.send_message(
        user_id,
        f"💵 Balansingiz: {user[3]:,} so'm",
        reply_markup=main_menu_keyboard()
    )

# Botni ishga tushirish
def main():
    print("Bot ishga tushdi...")
    init_db()
    bot.polling(none_stop=True)

if __name__ == "__main__":
    main()
