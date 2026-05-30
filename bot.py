import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup, ReplyKeyboardMarkup, KeyboardButton
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes, ConversationHandler
from config import BOT_TOKEN, ADMIN_IDS
from data import CATALOG, ORDERS

logging.basicConfig(format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", level=logging.INFO)
logger = logging.getLogger(__name__)

CHOOSING_SIZE, CHOOSING_QUANTITY, ENTERING_ADDRESS, ENTERING_PHONE = range(4)

async def start(update, context):
    context.user_data.clear()
    keyboard = ReplyKeyboardMarkup([[KeyboardButton("👗 Каталог"), KeyboardButton("🛒 Корзина")],[KeyboardButton("📦 Мои заказы"), KeyboardButton("📞 Контакты")]], resize_keyboard=True)
    await update.message.reply_text("👋 Привет! Добро пожаловать в наш магазин одежды! 🛍️\nВыберите раздел 👇", reply_markup=keyboard)

async def show_catalog(update, context):
    keyboard = [[InlineKeyboardButton(f"{c['emoji']} {c['name']}", callback_data=f"cat_{cid}")] for cid, c in CATALOG.items()]
    await update.message.reply_text("👗 Наш каталог\n\nВыберите категорию:", reply_markup=InlineKeyboardMarkup(keyboard))

async def show_category(update, context):
    query = update.callback_query
    await query.answer()
    category_id = query.data.replace("cat_", "")
    category = CATALOG.get(category_id)
    keyboard = [[InlineKeyboardButton(f"{item['name']} — {item['price']} руб.", callback_data=f"item_{category_id}_{item_id}")] for item_id, item in category["items"].items()]
    keyboard.append([InlineKeyboardButton("Назад", callback_data="back_catalog")])
    await query.edit_message_text(f"{category['emoji']} {category['name']}\n\nВыберите товар:", reply_markup=InlineKeyboardMarkup(keyboard))

async def show_item(update, context):
    query = update.callback_query
    await query.answer()
    _, category_id, item_id = query.data.split("_", 2)
    item = CATALOG[category_id]["items"][item_id]
    text = f"{item['name']}\n\nЦена: {item['price']} руб.\nРазмеры: {' | '.join(item['sizes'])}\n\n{item['description']}"
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("Добавить в корзину", callback_data=f"add_{category_id}_{item_id}")],[InlineKeyboardButton("Назад", callback_data=f"cat_{category_id}")]])
    await query.edit_message_text(text, reply_markup=keyboard)

async def back_catalog(update, context):
    query = update.callback_query
    await query.answer()
    keyboard = [[InlineKeyboardButton(f"{c['emoji']} {c['name']}", callback_data=f"cat_{cid}")] for cid, c in CATALOG.items()]
    await query.edit_message_text("Каталог\n\nВыберите категорию:", reply_markup=InlineKeyboardMarkup(keyboard))

async def add_to_cart_start(update, context):
    query = update.callback_query
    await query.answer()
    _, category_id, item_id = query.data.split("_", 2)
    item = CATALOG[category_id]["items"][item_id]
    context.user_data["pending_item"] = {"category_id": category_id, "item_id": item_id, "name": item["name"], "price": item["price"]}
    keyboard = [[InlineKeyboardButton(size, callback_data=f"size_{size}")] for size in item["sizes"]]
    await query.edit_message_text(f"Выберите размер для {item['name']}:", reply_markup=InlineKeyboardMarkup(keyboard))
    return CHOOSING_SIZE

async def choose_size(update, context):
    query = update.callback_query
    await query.answer()
    context.user_data["pending_item"]["size"] = query.data.replace("size_", "")
    keyboard = InlineKeyboardMarkup([[InlineKeyboardButton("1", callback_data="qty_1"), InlineKeyboardButton("2", callback_data="qty_2"), InlineKeyboardButton("3", callback_data="qty_3")]])
    await query.edit_message_text("Выберите количество:", reply_markup=keyboard)
    return CHOOSING_QUANTITY

async def choose_quantity(update, context):
    query = update.callback_query
    await query.answer()
    pending = context.user_data["pending_item"]
    pending["quantity"] = int(query.data.replace("qty_", ""))
    context.user_data.setdefault("cart", []).append(pending.copy())
    await query.edit_message_text(f"{pending['name']} добавлен в корзину!")
    return ConversationHandler.END

async def show_cart(update, context):
    cart = context.user_data.get("cart", [])
    if not cart:
        await update.message.reply_text("Корзина пуста.")
        return
    total = sum(i["price"] * i["quantity"] for i in cart)
    text = "Ваша корзина:\n\n" + "\n".join(f"{i+1}. {item['name']} ({item['size']}) x{item['quantity']} = {item['price']*item['quantity']} руб." for i, item in enumerate(cart)) + f"\n\nИтого: {total} руб."
    await update.message.reply_text(text, reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Оформить заказ", callback_data="checkout")],[InlineKeyboardButton("Очистить", callback_data="clear_cart")]]))

async def clear_cart(update, context):
    query = update.callback_query
    await query.answer()
    context.user_data["cart"] = []
    await query.edit_message_text("Корзина очищена.")

async def checkout_start(update, context):
    query = update.callback_query
    await query.answer()
    await query.edit_message_text("Введите адрес доставки:")
    return ENTERING_ADDRESS

async def enter_address(update, context):
    context.user_data["order_address"] = update.message.text
    await update.message.reply_text("Введите номер телефона:")
    return ENTERING_PHONE

async def enter_phone(update, context):
    user = update.effective_user
    cart = context.user_data.get("cart", [])
    total = sum(i["price"] * i["quantity"] for i in cart)
    order_id = len(ORDERS) + 1
    order = {"id": order_id, "user_id": user.id, "username": user.username or user.first_name, "items": cart.copy(), "address": context.user_data["order_address"], "phone": update.message.text, "total": total, "status": "Новый"}
    ORDERS.append(order)
    await update.message.reply_text(f"Заказ №{order_id} оформлен!\nИтого: {total} руб.\nСпасибо!")
    for admin_id in ADMIN_IDS:
        try:
            await context.bot.send_message(admin_id, f"Новый заказ №{order_id}\n@{order['username']}\n{total} руб.\n{order['address']}\n{order['phone']}", reply_markup=InlineKeyboardMarkup([[InlineKeyboardButton("Принять", callback_data=f"adm_accept_{order_id}"), InlineKeyboardButton("Отклонить", callback_data=f"adm_reject_{order_id}")]]))
        except: pass
    context.user_data["cart"] = []
    return ConversationHandler.END

async def my_orders(update, context):
    user_orders = [o for o in ORDERS if o["user_id"] == update.effective_user.id]
    if not user_orders:
        await update.message.reply_text("У вас пока нет заказов.")
        return
    await update.message.reply_text("Ваши заказы:\n\n" + "\n".join(f"№{o['id']} — {o['total']} руб. — {o['status']}" for o in user_orders[-5:]))

async def contacts(update, context):
    await update.message.reply_text("Контакты\n\nТелефон: +7 (999) 123-45-67\nПн-Пт, 10:00-20:00")

async def cancel_order(update, context):
    await update.message.reply_text("Отменено.")
    return ConversationHandler.END

async def admin_action(update, context):
    query = update.callback_query
    await query.answer()
    parts = query.data.split("_")
    order_id = int(parts[2])
    order = next((o for o in ORDERS if o["id"] == order_id), None)
    if not order: return
    order["status"] = "Принят" if parts[1] == "accept" else "Отклонён"
    await query.edit_message_text(query.message.text + f"\nСтатус: {order['status']}")
    try:
        await context.bot.send_message(order["user_id"], f"Ваш заказ №{order_id} — {order['status']}")
    except: pass

def main():
    app = Application.builder().token(BOT_TOKEN).build()
    add_handler = ConversationHandler(entry_points=[CallbackQueryHandler(add_to_cart_start, pattern=r"^add_")], states={CHOOSING_SIZE: [CallbackQueryHandler(choose_size, pattern=r"^size_")], CHOOSING_QUANTITY: [CallbackQueryHandler(choose_quantity, pattern=r"^qty_")]}, fallbacks=[CommandHandler("cancel", cancel_order)])
    checkout_handler = ConversationHandler(entry_points=[CallbackQueryHandler(checkout_start, pattern="^checkout$")], states={ENTERING_ADDRESS: [MessageHandler(filters.TEXT & ~filters.COMMAND, enter_address)], ENTERING_PHONE: [MessageHandler(filters.TEXT & ~filters.COMMAND, enter_phone)]}, fallbacks=[CommandHandler("cancel", cancel_order)])
    app.add_handler(CommandHandler("start", start))
    app.add_handler(add_handler)
    app.add_handler(checkout_handler)
    app.add_handler(MessageHandler(filters.Regex("^👗 Каталог$"), show_catalog))
    app.add_handler(MessageHandler(filters.Regex("^🛒 Корзина$"), show_cart))
    app.add_handler(MessageHandler(filters.Regex("^📦 Мои заказы$"), my_orders))
    app.add_handler(MessageHandler(filters.Regex("^📞 Контакты$"), contacts))
    app.add_handler(CallbackQueryHandler(show_category, pattern=r"^cat_"))
    app.add_handler(CallbackQueryHandler(show_item, pattern=r"^item_"))
    app.add_handler(CallbackQueryHandler(back_catalog, pattern="^back_catalog$"))
    app.add_handler(CallbackQueryHandler(clear_cart, pattern="^clear_cart$"))
    app.add_handler(CallbackQueryHandler(admin_action, pattern=r"^adm_"))
    print("Бот запущен!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
