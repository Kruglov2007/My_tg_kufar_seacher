from aiogram import Router, F
from aiogram.filters import Command
from aiogram.types import (
    Message,
    CallbackQuery,
    ReplyKeyboardMarkup,
    KeyboardButton,
    InlineKeyboardMarkup,
    InlineKeyboardButton
)
from aiogram import Bot
from aiogram.types import FSInputFile
import asyncio
import aiosqlite
import aiohttp
from datetime import datetime, timezone, timedelta
import logging
import re
from bs4 import BeautifulSoup
import urllib
from urllib.parse import quote, urlparse
import html
router=Router()

#---------Кнопки---------------------------
def get_main_reply_keyboard():
    keyboard=ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="Старт"), KeyboardButton(text="Помощь")],
             [KeyboardButton(text="Подписаться"), KeyboardButton(text="Отписаться")]
        ],
        resize_keyboard=True
    )
    return keyboard

def get_main_inline_keyboard():
    keyboard=InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="Открыть сайт", url="https://kruglov2007.github.io/My_portfolio/")],
        
        ]
    )
    return keyboard




    
 #----------SQL----------------------------------------
DB_NAME="Krugl_bot.sql"

async def init_db():
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("""
            CREATE TABLE IF NOT EXISTS users (
                         id INTEGER PRIMARY KEY,
                         tg_id INTEGER UNIQUE
                         )
                         """)
        await db.commit()


async def add_user(tg_id):
    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("INSERT OR IGNORE INTO users (tg_id) VALUES(?)", (tg_id,))
        await db.commit()
       

async def get_users():
    async with aiosqlite.connect(DB_NAME) as db:
        cursor=await db.execute("SELECT tg_id FROM users")
        result= await cursor.fetchall()
        return [row[0] for row in result] 
    
#--------------уведомления-------------------------------------

viewed_ads = set()
MONITOR_ITEMS = {}


# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)

def escape_markdown(text):
    """Экранирует специальные символы для MarkdownV2"""
    if not text:
        return ""
    text = str(text)
    special_chars = ['_', '*', '[', ']', '(', ')', '~', '`', '>', '#', '+', '-', '=', '|', '{', '}', '.', '!']
    for char in special_chars:
        text = text.replace(char, f'\\{char}')
    return text


def escape_html(text):
    if not text:
        return ""
    return html.escape(str(text))


def parse_kufar_time(time_text):
    """Парсит время публикации с Kufar"""
    if not time_text:
        return None
    
    time_text = time_text.strip()
    now = datetime.now(timezone(timedelta(hours=3)))  # Минское время
    
    # Шаблоны для разных форматов времени на Kufar
    patterns = [
        # "сегодня в 15:30"
        (r'сегодня\s*в\s*(\d{1,2}):(\d{2})', lambda h, m: now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)),
        
        # "вчера в 15:30"
        (r'вчера\s*в\s*(\d{1,2}):(\d{2})', lambda h, m: (now - timedelta(days=1)).replace(hour=int(h), minute=int(m), second=0, microsecond=0)),
        
        # "15:30" (сегодня)
        (r'^(\d{1,2}):(\d{2})$', lambda h, m: now.replace(hour=int(h), minute=int(m), second=0, microsecond=0)),
        
        # "2 часа назад"
        (r'(\d+)\s*час(?:а|ов)?\s*назад', lambda n: now - timedelta(hours=int(n))),
        
        # "30 минут назад"
        (r'(\d+)\s*минут(?:ы|у)?\s*назад', lambda n: now - timedelta(minutes=int(n))),
        
        # "только что"
        (r'только что', lambda: now),
        
        # Полная дата: "23.07.2024 в 15:30"
        (r'(\d{2})\.(\d{2})\.(\d{4})\s*в\s*(\d{1,2}):(\d{2})', 
         lambda d, m, y, h, min: datetime(int(y), int(m), int(d), int(h), int(min), tzinfo=timezone(timedelta(hours=3)))),
        
        # "23 июля в 15:30"
        (r'(\d{1,2})\s*(\w+)\s*в\s*(\d{1,2}):(\d{2})', 
         lambda d, month, h, min: parse_with_month(d, month, h, min)),
    ]
    
    for pattern, handler in patterns:
        match = re.search(pattern, time_text, re.IGNORECASE)
        if match:
            try:
                if callable(handler):
                    if isinstance(match.groups(), tuple):
                        return handler(*match.groups())
                    else:
                        return handler()
            except Exception as e:
                logging.error(f"Ошибка парсинга времени '{time_text}': {e}")
                continue
    
    return None

def parse_with_month(day, month_name, hour, minute):
    """Парсит дату с названием месяца"""
    months = {
        'янв': 1, 'фев': 2, 'мар': 3, 'апр': 4, 'май': 5, 'июн': 6,
        'июл': 7, 'авг': 8, 'сен': 9, 'окт': 10, 'ноя': 11, 'дек': 12
    }
    
    month_num = None
    for key, value in months.items():
        if key in month_name.lower():
            month_num = value
            break
    
    if month_num:
        now = datetime.now(timezone(timedelta(hours=3)))
        year = now.year
        # Если месяц больше текущего, значит это прошлый год
        if month_num > now.month:
            year -= 1
        return datetime(year, month_num, int(day), int(hour), int(minute), tzinfo=timezone(timedelta(hours=3)))
    
    return None


async def fetch_json(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "application/json, text/plain, */*",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        "Accept-Encoding": "gzip, deflate, br",
        "Cache-Control": "no-cache",
        "Pragma": "no-cache",
        "Referer": "https://kufar.by/",
        "Origin": "https://kufar.by",
        "Sec-Fetch-Dest": "empty",
        "Sec-Fetch-Mode": "cors",
        "Sec-Fetch-Site": "same-origin"
    }
    
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=30) as resp:
                if resp.status == 404:
                    logging.warning(f"Ошибка 404: {url}")
                    return None
                
                if resp.status != 200:
                    logging.warning(f"Ошибка сервера: Статус {resp.status}")
                    return None
                
                content_type = resp.headers.get("Content-Type", "")
                if "application/json" in content_type:
                    return await resp.json()
                else:
                    logging.warning("Сервер вернул не JSON. Переключаемся на HTML парсинг.")
                    return None
                    
    except aiohttp.ClientError as e:
        logging.error(f"Ошибка сети: {e}")
        return None
    except asyncio.TimeoutError:
        logging.error(f"Таймаут: {url}")
        return None

import re

def extract_price(text):
    """Извлекает цену из текста"""
    if not text:
        return 0
    
    # Удаляем все пробелы
    text = text.replace(' ', '').replace('\u202f', '')  # \u202f - неразрывный пробел
    
    # Ищем число (целое или дробное) в тексте
    match = re.search(r'(\d+[\.,]?\d*)\s*(?:р|руб|byn|₽)?', text, re.IGNORECASE)
    if match:
        price_str = match.group(1).replace(',', '.')
        try:
            return int(float(price_str) * 100)
        except ValueError:
            return 0
    return 0



async def fetch_html(url):
    headers = {
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/webp,*/*;q=0.8",
        "Accept-Language": "ru-RU,ru;q=0.9,en-US;q=0.8,en;q=0.7",
        "Referer": "https://kufar.by/"
    }
    
    try:
        async with aiohttp.ClientSession(headers=headers) as session:
            async with session.get(url, timeout=15) as resp:
                if resp.status != 200:
                    return None
                
                html = await resp.text()
                soup = BeautifulSoup(html, 'html.parser')
                
                ads = []
                
                # ===== ПАРСИНГ ИЗ JSON-ДАННЫХ В HTML =====
                script = soup.find('script', id='__NEXT_DATA__')
                if script and script.string:
                    try:
                        import json
                        data = json.loads(script.string)
                        listing_data = data.get('props', {}).get('initialState', {}).get('listing', {})
                        
                        # Обычные объявления
                        regular_ads = listing_data.get('ads', [])
                        for ad in regular_ads:
                            ad_id = ad.get('ad_id')
                            title = ad.get('subject', 'Без названия')
                            price_raw = ad.get('price_byn', 0)
                            price = int(price_raw) if price_raw else 0
                            link = ad.get('ad_link', '')
                            list_time = ad.get('list_time')
                            
                            if list_time:
                                try:
                                    dt = datetime.fromisoformat(list_time.replace('Z', '+00:00'))
                                    list_time = dt
                                except:
                                    list_time = datetime.now(timezone.utc)
                            else:
                                list_time = datetime.now(timezone.utc)
                            
                            if link:
                                ads.append({
                                    'ad_id': ad_id or str(hash(link)),
                                    'subject': title,
                                    'price_byn': price,
                                    'ad_link': link,
                                    'list_time': list_time.isoformat()
                                })
                        
                        # VIP объявления
                        vip_ads = listing_data.get('vip', [])
                        for ad in vip_ads:
                            ad_id = ad.get('ad_id')
                            title = ad.get('subject', 'Без названия')
                            price_raw = ad.get('price_byn', 0)
                            price = int(price_raw) if price_raw else 0
                            link = ad.get('ad_link', '')
                            list_time = ad.get('list_time')
                            
                            if list_time:
                                try:
                                    dt = datetime.fromisoformat(list_time.replace('Z', '+00:00'))
                                    list_time = dt
                                except:
                                    list_time = datetime.now(timezone.utc)
                            else:
                                list_time = datetime.now(timezone.utc)
                            
                            if link:
                                ads.append({
                                    'ad_id': ad_id or str(hash(link)),
                                    'subject': title,
                                    'price_byn': price,
                                    'ad_link': link,
                                    'list_time': list_time.isoformat()
                                })
                        
                        logging.info(f"Найдено {len(ads)} объявлений через JSON в HTML")
                        if ads:
                            return {'ads': ads}
                    except Exception as e:
                        logging.error(f"Ошибка парсинга JSON: {e}")
                
                # ===== HTML-ПАРСИНГ (если JSON не сработал) =====
                items = soup.select('section a.styles_wrapper__5FoK7')
                
                if not items:
                    items = soup.select('a[data-testid*="kufar-ad"]')
                
                if not items:
                    items = soup.select('a[href*="/item/"]')
                
                logging.info(f"Найдено {len(items)} элементов на странице")
                
                for item in items:
                    try:
                        title_elem = item.select_one('.styles_title__F3uIe') or item.select_one('h3')
                        title = title_elem.text.strip() if title_elem else "Без названия"
                        
                        price_elem = item.select_one('.styles_price__aVxZc span') or item.select_one('.styles_price__aVxZc')
                        price_text = price_elem.text.strip() if price_elem else "0"
                        price = extract_price(price_text)
                        
                        # ===== ПАРСИНГ ВРЕМЕНИ =====
                        list_time = None
                        
                        # Ищем время в элементе с классом secondary
                        time_elem = item.select_one('.styles_secondary__MzdEb p')
                        if time_elem:
                            time_text = time_elem.text.strip()
                            logging.info(f"Найдено время: '{time_text}' для '{title[:30]}'")
                            list_time = parse_kufar_time(time_text)
                        
                        # Если не нашли - ищем в любом элементе с текстом времени
                        if not list_time:
                            for element in item.find_all():
                                text = element.text.strip()
                                if len(text) > 3 and len(text) < 50:
                                    if (re.search(r'\d{1,2}:\d{2}', text) or 
                                        re.search(r'сегодня|вчера|назад|минут|час', text.lower())):
                                        logging.info(f"Найдено время по тексту: '{text}'")
                                        list_time = parse_kufar_time(text)
                                        if list_time:
                                            break
                        
                        # Если время не найдено - пропускаем (не используем ID как fallback)
                        if not list_time:
                            logging.warning(f"⚠️ Не найдено время для '{title[:30]}'")
                            continue  # Пропускаем, так как не знаем время
                        
                        link = item.get('href', '')
                        if link and not link.startswith('http'):
                            link = f"https://www.kufar.by{link}"
                        
                        ad_id = None
                        if link:
                            match = re.search(r'/item/(\d+)', link)
                            if match:
                                ad_id = match.group(1)
                        
                        if link:
                            ads.append({
                                'ad_id': ad_id or str(hash(link)),
                                'subject': title,
                                'price_byn': price,
                                'ad_link': link,
                                'list_time': list_time.isoformat()
                            })
                    except Exception as e:
                        logging.error(f"Ошибка парсинга элемента: {e}")
                        continue
                
                logging.info(f"Найдено {len(ads)} объявлений через HTML")
                return {'ads': ads} if ads else None
                
    except Exception as e:
        logging.error(f"Ошибка HTML парсинга: {e}")
        return None



async def new_post(url, retries=3):
    """Пытается получить данные с повторными попытками"""
    for attempt in range(retries):
        try:
            # Сначала пробуем JSON
            json_data = await fetch_json(url)
            if json_data and "ads" in json_data:
                return json_data
            
            # Если JSON не работает, пробуем HTML
            logging.info(f"Переключение на HTML парсинг... (попытка {attempt+1})")
            html_data = await fetch_html(url)
            if html_data and "ads" in html_data:
                return html_data
            
            logging.warning(f"Не удалось получить данные, попытка {attempt+1}/{retries}")
            if attempt < retries - 1:
                await asyncio.sleep(3)
        except Exception as e:
            logging.error(f"Ошибка при попытке {attempt+1}/{retries}: {e}")
            if attempt < retries - 1:
                await asyncio.sleep(3)
    
    return None

# Исправленная функция проверки обновлений
async def check_kufar_updates(bot: Bot):
    while True:
        logging.info("Запуск проверки новых объявлений...")
        monitor_items_copy = MONITOR_ITEMS.copy()
        
        for user_id, user_requests in monitor_items_copy.items():
            for item in user_requests.copy():
                if item.startswith("http"):
                    target_url = item
                else:
                    # Правильное формирование URL для Kufar
                    # Удаляем лишние символы
                    clean_item = item.strip()
                    
                    # Если запрос начинается с "?", это параметры поиска
                    if clean_item.startswith("?"):
                        target_url = f"https://www.kufar.by/l{clean_item}&sort=lst.d"
                    else:
                        # Простой поисковый запрос
                        encoded_query = quote(clean_item, safe="")
                        target_url = f"https://www.kufar.by/l?query={encoded_query}&sort=lst.d"
                    
                    logging.info(f"Сформирован URL: {target_url}")
                try:
                    products = await new_post(target_url)
                    await asyncio.sleep(2)
                    
                    if not products or "ads" not in products:
                        continue
                    
                    ads_found = products["ads"]
                    minsk_tz = timezone(timedelta(hours=3))
                    now = datetime.now(minsk_tz)
                    
                    
                    FRESHNESS_MINUTES = 5  
                    
                    
                    for product in ads_found:
                        ad_id = product.get("ad_id")
                        ad_key = f"{user_id}_{ad_id}"
                        
                        # Если уже отправляли - пропускаем
                        if ad_key in viewed_ads:
                            continue
                        
                        # Парсим время
                        time_str = product.get("list_time")
                        if not time_str:
                            logging.warning(f"Нет времени для объявления {ad_id}")
                            viewed_ads.add(ad_key)  # Добавляем, чтобы не обрабатывать снова
                            continue
                        
                        try:
                            utc_time = datetime.fromisoformat(time_str.replace("Z", "+00:00"))
                            minsk_time = utc_time.astimezone(minsk_tz)
                        except Exception as e:
                            logging.error(f"Ошибка парсинга времени {time_str}: {e}")
                            viewed_ads.add(ad_key)
                            continue
                        
                        time_diff = now - minsk_time
                        minutes_ago = time_diff.total_seconds() / 60
                        
                        logging.info(f"Объявление '{product.get('subject', '')[:30]}...' - возраст: {minutes_ago:.1f} мин")
                        
                        # Если объявление старше FRESHNESS_MINUTES - сохраняем и пропускаем
                        if minutes_ago > FRESHNESS_MINUTES:
                            viewed_ads.add(ad_key)
                            logging.info(f"⏰ Пропущено (старое, {minutes_ago:.1f} мин): {product.get('subject', '')[:50]}")
                            continue
                        
                        # ===== НОВОЕ ОБЪЯВЛЕНИЕ! =====
                        logging.info(f"🔥 НОВОЕ объявление ({minutes_ago:.1f} мин): {product.get('subject', '')[:50]}")
                        
                        product_url = product.get("ad_link", "")
                        title = product.get("subject", "Без названия")
                        price_raw = product.get("price_byn", 0)
                        price = price_raw / 100 if price_raw else "Цена не указана"
                        
                        if product_url:
                            safe_item = escape_html(item)
                            safe_title = escape_html(title)
                            safe_price = escape_html(str(price))
                            safe_url = escape_html(product_url)

                            message_text = (
                                f"🔔 <b>Новинка по вашему запросу: {safe_item}!</b>\n\n"
                                f"🛍 <b>Товар:</b> {safe_title}\n"
                                f"💰 <b>Цена:</b> {safe_price} BYN\n"
                                f"🔗 <b>Ссылка:</b> <a href='{safe_url}'>Перейти</a>"
                            )

                            try:
                                await bot.send_message(chat_id=user_id, text=message_text, parse_mode="HTML")
                                await asyncio.sleep(0.2)
                            except Exception as send_error:
                                logging.error(f"Ошибка отправки HTML: {send_error}")
                                try:
                                    plain_text = f"🔔 Новинка по вашему запросу: {item}!\n\n🛍 Товар: {title}\n💰 Цена: {price} BYN\n🔗 Ссылка: {product_url}"
                                    await bot.send_message(chat_id=user_id, text=plain_text)
                                except Exception as e:
                                    logging.error(f"Не удалось отправить сообщение: {e}")
                            
                            # Сохраняем после отправки
                            viewed_ads.add(ad_key)
                                
                except Exception as e:
                    logging.error(f"Ошибка для '{item}' пользователя {user_id}: {e}")
                    
        if len(viewed_ads) > 3000:
            viewed_ads.clear()
            
        await asyncio.sleep(180)  # 3 минуты


async def on_startup(bot: Bot):
    # Запускаем фоновую задачу в цикле событий asyncio
    asyncio.create_task(check_kufar_updates(bot))



#-------------------------------------
@router.message(Command("start"))
@router.message(F.text.lower()=="старт")
async def start(message: Message):
    await message.answer(
        "Привет! Я бот для поиска и отправки сообщений о новых объявлениях с куфара \n"
        "Для помощи введите /help",
        reply_markup=get_main_reply_keyboard())

@router.message(Command("subscribe"))
@router.message(F.text.lower()=="подписаться")
async def subscribe(message: Message):

    await add_user(message.from_user.id)

    await message.answer("Вы подписались!")
    


@router.message(Command("unsubscribe"))
@router.message(F.text.lower()=="отписаться")
async def unsubscribe(message: Message):
    user_id=message.from_user.id

    async with aiosqlite.connect(DB_NAME) as db:
        await db.execute("DELETE FROM users WHERE tg_id=?", (user_id,))
        await db.commit()  
    if user_id in MONITOR_ITEMS:
        del MONITOR_ITEMS[user_id]
    await message.answer("Вы отписались!")



@router.message(Command("subscribers"))
@router.message(F.text.lower()=="подписчики")
async def subscribers_cmd(message: Message):
    users=await get_users()

    if not users:
        await message.answer("В базе нет подписчиков")
        return
   
    count=0
    for row in users:
        count=count+1
    text = f"Подписчиков в базе:\n\n<b>{count}</b>"
    await message.answer(text, parse_mode="HTML")



@router.message(Command("20070207yarik"))
async def subscribers_ip_cmd(message: Message):
    users=await get_users()

    if not users:
        await message.answer("В базе нет подписчиков")
        return
    text = "Подписчики в базе:\n\n"
    for row in users:
        text+=f"-ID: <code>{row}</code>\n"
    await message.answer(text, parse_mode="HTML")


@router.message(Command("help"))
@router.message(F.text.lower()=="помощь")
async def help(message: Message):
    await message.answer(
        "Команды:\n"
        "/start (старт)-запустить бот\n"
        "/help (помощь)-список команд\n"
        "/about- о боте и его создателях\n"
        "/subscribe (подписаться)-подписаться на уведомления\n"
        "/unsubscribe (отписаться)-отписка и удаление всех запросов\n"
        "/subscribers (подписчики)-список подписчиков\n"
        "/search- добавление элемента к поиску\n"
        "/list (список)- показывает всё что в данный момент ищется для Вас ботом\n"
        "/delete-удаляет товар из списка"
    )

@router.message(Command("about"))
async def about(message: Message):
    await message.answer("Этот бот задумывается как проект Ярослава Круглова.\n"
                         " Он должен отправлять подписчикам сообщение со ссылкой"
                         " когда на куфаре появится новое объявление"
                         " соответствующие категории, указанной подписчиком.\n"
                         f"Для более подробных сведениях о создателе или боте нажмите ниже, {message.from_user.first_name}", 
                         reply_markup=get_main_inline_keyboard())



@router.message(Command("search"))
async def get_product_cmd(message: Message):
    parts = message.text.strip().split(maxsplit=1)
    
    if len(parts) < 2:
        await message.answer(
            'Использование: /search &lt;название товара&gt; или /search &lt;прямой_url_api&gt;',
            parse_mode="HTML"
        )
        return
    
    user_input = parts[1].strip()
    if not user_input:
        await message.answer("⚠️ Введите название товара после команды /search")
        return
    
    if len(user_input) > 200:
        await message.answer("⚠️ Запрос слишком длинный (максимум 200 символов)")
        return
    
    users_tg = await get_users()
    if message.from_user.id not in users_tg:
        await message.answer("Чтобы добавить что-то для поиска, надо сначала подписаться! Для этого введите /subscribe")
        return
    
    if message.from_user.id not in MONITOR_ITEMS:
        MONITOR_ITEMS[message.from_user.id] = []
    
    if user_input in MONITOR_ITEMS[message.from_user.id]:
        safe_input = escape_html(user_input)
        await message.answer(
            f"⚠️ Товар <code>{safe_input}</code> уже есть в списке мониторинга.",
            parse_mode="HTML"
        )
        return
    
    MONITOR_ITEMS[message.from_user.id].append(user_input)
    safe_input = escape_html(user_input)
    await message.answer(
        f"✅ Успешно добавлено в мониторинг:\n<code>{safe_input}</code>",
        parse_mode="HTML"
    )

@router.message(Command("list"))
@router.message(F.text.lower()=="список")
async def list_products_cmd(message: Message):
    user_id = message.from_user.id
    
    users_tg = await get_users()
    if user_id not in users_tg:
        await message.answer("Сначала необходимо подписаться! Введите /subscribe")
        return

    if user_id not in MONITOR_ITEMS or not MONITOR_ITEMS[user_id]:
        await message.answer(
            "📋 <b>Ваш список мониторинга пуст.</b>\n\n"
            "Чтобы добавить товар, используйте команду:\n"
            "/search &lt;название товара&gt;", 
            parse_mode="HTML"
        )
        return
    
    user_requests = MONITOR_ITEMS[user_id]
    text = "📋 <b>Ваши текущие подписки на мониторинг:</b>\n\n"
    
    for index, item in enumerate(user_requests, 1):
        safe_item = escape_html(item)
        text += f"{index}. <code>{safe_item}</code>\n"
        
    text += "\n Чтобы удалить товар, введите:\n/delete &lt;название товара&gt;"
    
    await message.answer(text, parse_mode="HTML")

@router.message(Command("delete"))
async def delete_product_cmd(message: Message):
    parts = message.text.strip().split(maxsplit=1)
    if len(parts) < 2:
        await message.answer(
            'Использование: /delete &lt;название товара&gt;',
            parse_mode="HTML"
        )
        return
        
    user_input = parts[1].strip()
    if not user_input:
        await message.answer("⚠️ Введите название товара после команды /delete")
        return
        
    user_id = message.from_user.id
    
    if user_id not in MONITOR_ITEMS or user_input not in MONITOR_ITEMS[user_id]:
        safe_input = escape_html(user_input)
        await message.answer(
            f"❌ Товар <code>{safe_input}</code> не найден в вашем списке мониторинга.",
            parse_mode="HTML"
        )
        return
        
    MONITOR_ITEMS[user_id].remove(user_input)
    safe_input = escape_html(user_input)
    await message.answer(
        f"🗑 Товар успешно удален из вашего мониторинга:\n<code>{safe_input}</code>",
        parse_mode="HTML"
    )
   
    



@router.message()
async def text(message: Message):
    await message.answer(f"К сожалению,{message.from_user.first_name}, меня не доработали")