import logging
import asyncio
import uuid

from aiogram import Bot, Dispatcher, types, F
from aiogram.client.default import DefaultBotProperties
from aiogram.types import Message, CallbackQuery
from aiogram.utils.keyboard import InlineKeyboardBuilder
from aiogram.enums import ParseMode
from aiogram.fsm.state import State, StatesGroup
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.memory import MemoryStorage

# =================== CONFIG ===================
API_TOKEN = "8446164463:AAFIq5Jwg7a33HW-Cb-rujTBOmTm7XNr7v0"  # <- shu yerga tokenni qo'ying
ADMIN_ID = 7292598689  # admin telegram id (sizniki)

bot = Bot(token=API_TOKEN, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
dp = Dispatcher(storage=MemoryStorage())

# =================== TEMP DATABASE STRUCTURE ===================
# products: kalit -> ro'yxat (har bir bo'lim kaliti alohida)
# "main_menu" ichida esa qo'shilgan menyularni {'id': ..., 'name': ...} ko'rinishida saqlaymiz
products = {
    "jitka_aboy": [],
    "rodbn": [],
    "shpaklofka": [],
    "emutsa": [],
    "main_menu": []  # asosiy menyu ro'yxati (dinamik)
}

# =================== STATE CLASSES ===================
class BuyState(StatesGroup):
    choosing_category = State()
    choosing_product = State()
    asking_quantity = State()
    asking_more = State()
    asking_phone = State()
    confirming_order = State()

class AdminState(StatesGroup):
    choosing_section = State()
    adding_mainmenu_name = State()
    renaming_mainmenu = State()
    adding_name = State()
    adding_price = State()
    adding_image = State()

# =================== TEMP STORAGE ===================
admin_temp_data = {}   # {admin_id: {'section': section_id, ...}}
user_cart = {}         # {user_id: [items...]}

# ------------------- Helper functions -------------------
def new_menu_id() -> str:
    return "menu_" + uuid.uuid4().hex[:8]

def get_category_label(key: str) -> str:
    """Kategoriya kalitidan foydalanib ko'rsatma (label) qaytaradi."""
    if key in ("jitka_aboy", "rodbn", "shpaklofka", "emutsa"):
        mapping = {
            "jitka_aboy": "Jitka aboy",
            "rodbn": "Rodbn",
            "shpaklofka": "Shpaklofka",
            "emutsa": "Emutsa"
        }
        return mapping.get(key, key)
    # agar menu bo'lsa top name
    for m in products["main_menu"]:
        if m["id"] == key:
            return m["name"]
    return key

# =================== USER COMMANDS ===================
@dp.message(F.text == "/start")
async def cmd_start(msg: Message, state: FSMContext):
    builder = InlineKeyboardBuilder()
    # Standart kategoriyalar
    builder.button(text="1. Jitka aboy", callback_data="category_jitka_aboy")
    builder.button(text="2. Rodbn", callback_data="category_rodbn")
    builder.button(text="3. Shpaklofka", callback_data="category_shpaklofka")
    builder.button(text="4. Emutsa", callback_data="category_emutsa")

    # Dinamik asosiy menyular
    if products["main_menu"]:
        # start index = 5...
        for idx, menu in enumerate(products["main_menu"], start=5):
            # tugma callbackda kategoriya id ishlatiladi
            builder.button(text=f"{idx}. {menu['name']}", callback_data=f"category_{menu['id']}")

    builder.adjust(1)  # barcha tugmalar tagma-tag
    await msg.answer("🛍 <b>Kategoriya tanlang:</b>", reply_markup=builder.as_markup())
    await state.set_state(BuyState.choosing_category)

# =================== BUY PROCESS ===================
@dp.callback_query(F.data.startswith("category_"))
async def category_selected(callback: CallbackQuery, state: FSMContext):
    category = callback.data.replace("category_", "")
    await state.update_data(category=category)

    # Agar bu kalit products ichida bo'lmasa -> xato
    if category not in products:
        await callback.message.answer(f"❌ '{get_category_label(category)}' bo‘limida mahsulotlar yo‘q yoki bo‘lim mavjud emas.")
        return

    items = products.get(category, [])
    if not items:
        await callback.message.answer("❌ Bu bo‘limda mahsulotlar yo‘q.")
        return

    for idx, item in enumerate(items):
        builder = InlineKeyboardBuilder()
        builder.button(text="Tanlash", callback_data=f"product_{idx}")
        builder.adjust(1)
        if 'image' in item:
            await callback.message.answer_photo(
                photo=item['image'],
                caption=f"<b>{item['name']}</b>\nNarxi: {item['price']} so'm",
                reply_markup=builder.as_markup()
            )
        else:
            await callback.message.answer(
                f"{item['name']} - {item['price']} so'm",
                reply_markup=builder.as_markup()
            )

    await state.set_state(BuyState.choosing_product)

@dp.callback_query(F.data.startswith("product_"))
async def product_selected(callback: CallbackQuery, state: FSMContext):
    idx = int(callback.data.replace("product_", ""))
    data = await state.get_data()
    category = data.get("category")
    if not category or category not in products:
        return await callback.message.answer("❗ Kategoriya topilmadi. /start buyrug'ini bering.")
    try:
        product = products[category][idx]
    except (IndexError, KeyError):
        return await callback.message.answer("❗ Mahsulot topilmadi.")
    await state.update_data(selected_product=product)
    await callback.message.answer("📦 <b>Nechta dona olmoqchisiz?</b>")
    await state.set_state(BuyState.asking_quantity)

@dp.message(BuyState.asking_quantity)
async def ask_quantity(msg: Message, state: FSMContext):
    try:
        quantity = int(msg.text)
        data = await state.get_data()
        product = data['selected_product']
        user_cart.setdefault(msg.from_user.id, []).append({
            "name": product['name'],
            "price": product['price'],
            "quantity": quantity
        })
        builder = InlineKeyboardBuilder()
        builder.button(text="➕ Yana olish", callback_data="more_yes")
        builder.button(text="✅ Yakunlash", callback_data="more_no")
        builder.adjust(1)
        await msg.answer(
            f"🛒 <b>{product['name']}</b> mahsulotidan {quantity} dona qo‘shildi.\nYana mahsulot olasizmi?",
            reply_markup=builder.as_markup()
        )
        await state.set_state(BuyState.asking_more)
    except ValueError:
        await msg.answer("❗ Iltimos, son kiriting!")

@dp.callback_query(F.data.startswith("more_"))
async def ask_more(callback: CallbackQuery, state: FSMContext):
    if callback.data == "more_yes":
        await cmd_start(callback.message, state)
    else:
        await callback.message.answer("📱 Telefon raqamingizni yuboring (99891xxxxxxx):")
        await state.set_state(BuyState.asking_phone)

@dp.message(BuyState.asking_phone)
async def phone_received(msg: Message, state: FSMContext):
    phone = msg.text
    if not phone.startswith("998") or not phone.isdigit():
        await msg.answer("❗ To‘g‘ri telefon raqam kiriting (99891xxxxxxx)")
        return
    cart = user_cart.get(msg.from_user.id, [])
    total = sum(i['price'] * i['quantity'] for i in cart)
    summary = "\n".join([f"{i['name']} - {i['quantity']} dona - {i['price'] * i['quantity']} so'm" for i in cart]) or "— Bo‘sh —"
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Tasdiqlash", callback_data="confirm_order")
    builder.adjust(1)
    await state.update_data(phone=phone)
    await msg.answer(
        f"📦 <b>Buyurtma:</b>\n{summary}\n\n<b>Umumiy:</b> {total} so'm\n📞 Tel: {phone}",
        reply_markup=builder.as_markup()
    )
    await state.set_state(BuyState.confirming_order)

@dp.callback_query(F.data == "confirm_order")
async def confirm_order(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    cart = user_cart.get(callback.from_user.id, [])
    total = sum(i['price'] * i['quantity'] for i in cart)
    summary = "\n".join([f"{i['name']} - {i['quantity']} dona - {i['price'] * i['quantity']} so'm" for i in cart]) or "— Bo‘sh —"
    message = (
        f"🛒 <b>Yangi buyurtma!</b>\n"
        f"👤 Foydalanuvchi: @{callback.from_user.username or callback.from_user.full_name}\n"
        f"📞 Tel: {data.get('phone')}\n\n{summary}\n\n<b>Umumiy:</b> {total} so'm"
    )
    await bot.send_message(chat_id=ADMIN_ID, text=message)
    await callback.message.answer("✅ Buyurtmangiz qabul qilindi. Tez orada bog‘lanamiz.")
    await state.clear()
    user_cart[callback.from_user.id] = []

# =================== ADMIN PANEL ===================
@dp.message(F.text == "/admin")
async def admin_panel(msg: Message, state: FSMContext):
    if msg.from_user.id != ADMIN_ID:
        return await msg.answer("⛔ Siz admin emassiz.")
    builder = InlineKeyboardBuilder()

    # Standart 'kategoriya uchun mahsulot qo'shish' tugmalari:
    builder.button(text="1. Jitka aboy qo‘shish", callback_data="add_jitka_aboy")
    builder.button(text="2. Rodbn qo‘shish", callback_data="add_rodbn")
    builder.button(text="3. Shpaklofka qo‘shish", callback_data="add_shpaklofka")
    builder.button(text="4. Emutsa qo‘shish", callback_data="add_emutsa")

    # Asosiy menyu qo'shish tugmasi
    builder.button(text="5. Asosiy menyu qo‘shish", callback_data="add_mainmenu")

    # Agar mavjud dinamik menyular bo'lsa, har biriga 2 tugma: mahsulot qo'shish va nomini o'zgartirish
    if products["main_menu"]:
        builder.button(text="— Dinamik menyular —", callback_data="noop_section")
        for menu in products["main_menu"]:
            # Mahsulot qo'shish uchun tugma (admin ichiga mahsulot qo'shadi)
            builder.button(
                text=f"➕ {menu['name']} ga mahsulot qo‘shish",
                callback_data=f"addproduct_{menu['id']}"
            )
            # Nomi o'zgartirish uchun tugma
            builder.button(
                text=f"✏️ {menu['name']} nomini o'zgartirish",
                callback_data=f"rename_{menu['id']}"
            )

    builder.adjust(1)
    await msg.answer("🔧 <b>Admin panel:</b>", reply_markup=builder.as_markup())
    await state.set_state(AdminState.choosing_section)

@dp.callback_query(F.data.startswith("add_") | F.data.startswith("addproduct_"))
async def admin_choose_section(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return await callback.message.answer("⛔ Ruxsat yo‘q")
    data = callback.data

    # Qo'shish: standart bo'limlar
    if data.startswith("add_") and not data.startswith("addproduct_"):
        section = data.replace("add_", "")
        if section == "mainmenu":
            await callback.message.answer("🆕 Asosiy menyu nomini kiriting:")
            await state.set_state(AdminState.adding_mainmenu_name)
            return
        # standart bo'limga mahsulot qo'shish
        admin_temp_data[callback.from_user.id] = {"section": section}
        await callback.message.answer("📝 Mahsulot nomini kiriting:")
        await state.set_state(AdminState.adding_name)
        return

    # Dinamik menyuga mahsulot qo'shish: addproduct_<menu_id>
    if data.startswith("addproduct_"):
        menu_id = data.replace("addproduct_", "")
        # tekshirish
        found = any(m["id"] == menu_id for m in products["main_menu"])
        if not found:
            return await callback.message.answer("❗ Ushbu menyu topilmadi.")
        admin_temp_data[callback.from_user.id] = {"section": menu_id}
        await callback.message.answer(f"📝 '{get_category_label(menu_id)}' uchun mahsulot nomini kiriting:")
        await state.set_state(AdminState.adding_name)
        return

@dp.callback_query(F.data.startswith("rename_"))
async def admin_rename(callback: CallbackQuery, state: FSMContext):
    if callback.from_user.id != ADMIN_ID:
        return await callback.message.answer("⛔ Ruxsat yo‘q")
    menu_id = callback.data.replace("rename_", "")
    found = next((m for m in products["main_menu"] if m["id"] == menu_id), None)
    if not found:
        return await callback.message.answer("❗ Ushbu menyu topilmadi.")
    admin_temp_data[callback.from_user.id] = {"section": menu_id}
    await callback.message.answer(f"✏️ '{found['name']}' menyusining yangi nomini kiriting:")
    await state.set_state(AdminState.renaming_mainmenu)

@dp.message(AdminState.adding_mainmenu_name)
async def admin_add_mainmenu_name(msg: Message, state: FSMContext):
    name = msg.text.strip()
    if not name:
        return await msg.answer("❗ Bo‘sh nom qabul qilinmaydi.")
    menu_id = new_menu_id()
    # yangi menyu obyekti
    menu_obj = {"id": menu_id, "name": name}
    products["main_menu"].append(menu_obj)
    # yangi bo'lim uchun bo'sh ro'yxat hosil qilamiz
    products[menu_id] = []
    await msg.answer(f"✅ '{name}' asosiy menyularga qo‘shildi.")
    await admin_panel(msg, state)

@dp.message(AdminState.renaming_mainmenu)
async def admin_renaming_mainmenu(msg: Message, state: FSMContext):
    new_name = msg.text.strip()
    data = admin_temp_data.get(msg.from_user.id, {})
    menu_id = data.get("section")
    if not menu_id:
        return await msg.answer("❗ Ichki xatolik. Qayta urinib ko'ring.")
    found = next((m for m in products["main_menu"] if m["id"] == menu_id), None)
    if not found:
        return await msg.answer("❗ Menyu topilmadi.")
    found["name"] = new_name
    await msg.answer(f"✅ Menyu nomi '{new_name}' ga o'zgartirildi.")
    await state.clear()
    await admin_panel(msg, state)

@dp.message(AdminState.adding_name)
async def admin_add_name(msg: Message, state: FSMContext):
    admin_temp_data[msg.from_user.id] = admin_temp_data.get(msg.from_user.id, {})
    admin_temp_data[msg.from_user.id]['name'] = msg.text.strip()
    await msg.answer("💰 Narxini kiriting (raqam):")
    await state.set_state(AdminState.adding_price)

@dp.message(AdminState.adding_price)
async def admin_add_price(msg: Message, state: FSMContext):
    try:
        price = int(msg.text)
        admin_temp_data[msg.from_user.id]['price'] = price
        await msg.answer("📷 Mahsulot rasmini yuboring (rasm yuboring):")
        await state.set_state(AdminState.adding_image)
    except ValueError:
        await msg.answer("❗ Faqat raqam kiriting.")

@dp.message(AdminState.adding_image)
async def admin_add_image(msg: Message, state: FSMContext):
    if not msg.photo:
        return await msg.answer("❗ Iltimos, rasm yuboring.")
    file_id = msg.photo[-1].file_id
    data = admin_temp_data.get(msg.from_user.id)
    if not data or 'section' not in data:
        # agar section key yo'q bo'lsa (standart bo'limlardan kelmagan) — xatolik tekshiruvi
        # lekin ba'zan admin avval add_ tugmasini bosmay, bevosita /admin dan bosadi -> kiritilgan section bo'lmasligi mumkin
        # shu vaziyatda mahsulotni standart bo'limga qo'yish imkonini bermaymiz
        await msg.answer("❗ Ichki xatolik: bo‘lim aniqlanmadi. /admin ga qayting va qaytadan boshlang.")
        return

    section = data['section']
    item = {
        "name": data['name'],
        "price": data['price'],
        "image": file_id
    }
    # Agar section mavjud bo'lsa, qo'shamiz
    if section not in products:
        # agar section - dinamik menu id bo'lsa lekin products ichida yuq bo'lsa — yangi bo'lim ochamiz
        products[section] = []
    products[section].append(item)
    await msg.answer(f"✅ '{item['name']}' mahsuloti '{get_category_label(section)}' bo‘limiga qo‘shildi.")
    await state.clear()
    await admin_panel(msg, state)

# =================== RUN ===================
async def main():
    logging.basicConfig(level=logging.INFO)
    await dp.start_polling(bot)

if __name__ == "__main__":
    asyncio.run(main())
