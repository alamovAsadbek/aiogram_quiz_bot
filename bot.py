# python
import asyncio
import logging

# import uvloop
from aiogram import Bot, Dispatcher, F, types
from aiogram.client.default import DefaultBotProperties
from aiogram.filters import Command, StateFilter
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, KeyboardButton, ReplyKeyboardMarkup, CallbackQuery, InlineKeyboardMarkup, \
    InlineKeyboardButton, BotCommand, ReplyKeyboardRemove
from aiogram.types import PollAnswer
from aiogram.utils.keyboard import InlineKeyboardBuilder
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from config import settings
from database import get_session, engine, Base, AsyncSessionLocal
import crud
from keyboard import quiz_manage_kb, options_keyboard, main_kb, quiz_nav_keyboard
from models import Subject, Topic, Quiz, Question
from state import AdminStates, CreateTopicState, SubjectActionState, TopicStates, CreateQuizState, QuestionState, \
    QuizSolveState
from utils import is_admin

bot = Bot(
    token=settings.bot_token,
    default=DefaultBotProperties(parse_mode="HTML")
)
dp = Dispatcher()

# In-memory map poll_id -> question_id (simple)
poll_map: dict[str, int] = {}


# create tables on start
async def on_startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)


# Request phone number keyboard
def phone_request_kb():
    return ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="📱 Telefon raqamni yuborish", request_contact=True)]
        ],
        resize_keyboard=True,
        one_time_keyboard=True
    )


@dp.message(Command("start"))
async def handle_contact(message: types.Message):
    async with get_session() as session:  # <-- shunday ishlatish kerak
        user = await crud.create_user(
            session,
            telegram_id=message.from_user.id,
            phone=message.contact.phone_number if message.contact else None
        )
        await message.answer(f"Salom, {user.id}!")


@dp.message(F.contact)
async def handle_contact(message: Message):
    async with get_session() as session:
        contact = message.contact
        tg_id = message.from_user.id
        phone = contact.phone_number

        user = await crud.get_user_by_telegram(session, tg_id)

        if not user:
            user = await crud.create_user(
                session=session,
                telegram_id=tg_id,
                phone=phone
            )

        await message.answer("Xush kelibsiz!")


# Admin command to manage subjects
# bot.py
@dp.message(Command("admin"))
async def admin_panel(message: Message):
    async with get_session() as session:  # <-- bu yerda haqiqiy session olamiz
        user = await crud.get_user_by_telegram(session, message.from_user.id)

    if not user or not user.is_admin:
        await message.answer("Siz admin emassiz.")
        return

    await message.answer("Admin panel", reply_markup=main_kb())


@dp.message(F.text == "🔖 Fan yaratish")
async def create_subject_handler(message: Message, state: FSMContext):
    # Bekor qilish tugmasini qo'shamiz
    kb = ReplyKeyboardMarkup(
        keyboard=[
            [KeyboardButton(text="❌ Bekor qilish")],  # default button
        ],
        resize_keyboard=True
    )

    await message.answer(
        "Subject nomini kiriting:",
        reply_markup=kb
    )
    await state.set_state(AdminStates.await_subject_title)


from aiogram.types import Message, ReplyKeyboardRemove


@dp.message(F.text == "❌ Bekor qilish")
async def cancel_action(message: Message, state: FSMContext):
    # FSM state-ni tozalash
    await state.clear()

    await message.answer(
        "Bekor qilindi. Admin panelga qaytildi.",
        reply_markup=main_kb()
    )


@dp.message(AdminStates.await_subject_title)
async def receive_subject_title(message: Message, state: FSMContext):
    title = message.text.strip()

    async with get_session() as session:
        s = await crud.create_subject(session, title)

    await message.answer(f"Subject yaratildi: {s.title}")
    await state.clear()


# 1️⃣ Admin 📚 Mavzu yaratish tugmasini bosadi
@dp.message(lambda message: message.text == "📚 Mavzu yaratish")
async def start_create_topic(message: Message, state: FSMContext, session: AsyncSession = get_session()):
    if not await is_admin(message.from_user.id):
        await message.answer("Siz admin emassiz.")
        return

    async with get_session() as session:
        subjects = await crud.list_subjects(session)

    if not subjects:
        await message.answer("Hozircha fanlar mavjud emas.")
        return

    kb = InlineKeyboardBuilder()
    for s in subjects:
        kb.button(text=s.title, callback_data=f"choose_subject:{s.id}")

    await message.answer("Fan tanlang:", reply_markup=kb.as_markup())
    await state.set_state(CreateTopicState.choosing_subject)


# 2️⃣ Fan tanlanganda mavzu nomini kiritish so‘raladi
@dp.callback_query(lambda c: c.data.startswith("choose_subject:"))
async def choose_subject(callback: CallbackQuery, state: FSMContext, session: AsyncSession = get_session()):
    if not await is_admin(callback.from_user.id):
        await callback.message.answer("Siz admin emassiz.")
        return

    sub_id = int(callback.data.split(":")[1])
    await state.update_data(subject_id=sub_id)
    await callback.message.answer("Mavzu nomini kiriting:")
    await state.set_state(CreateTopicState.entering_topic_title)


# 3️⃣ Mavzu nomi kiritilganda bazaga saqlash
@dp.message(CreateTopicState.entering_topic_title)
async def receive_topic_title(message: Message, state: FSMContext):
    if not await is_admin(message.from_user.id):
        await message.answer("Siz admin emassiz.")
        return

    data = await state.get_data()
    sub_id = data.get("subject_id")
    title = message.text

    # AsyncSession ishlatish
    from database import AsyncSessionLocal
    async with AsyncSessionLocal() as session:
        topic = await crud.create_topic(session, title, sub_id)
        await message.answer(f"Mavzu yaratildi: {topic.title}")
        await state.clear()


@dp.message(Command("student"))
async def student_panel(message: Message):
    async with get_session() as session:  # <-- shu yerda async context ishlatildi
        subjects = await crud.list_subjects(session)

        if not subjects:
            await message.answer("Hozircha fanlar mavjud emas.")
            return

        kb = InlineKeyboardBuilder()
        for s in subjects:
            kb.button(text=s.title, callback_data=f"sub:{s.id}")

        await message.answer("Fanni tanlang:", reply_markup=kb.as_markup())


@dp.callback_query(F.data.startswith("subject:"))
async def subject_selected(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        topics = await crud.list_topics_by_subject(session, sub_id)

        kb = InlineKeyboardMarkup(
            inline_keyboard=[
                                [InlineKeyboardButton(text=t.title, callback_data=f"topic:{t.id}")] for t in topics
                            ] + [
                                [
                                    InlineKeyboardButton(text="🗑 O'chirish", callback_data=f"delete_subject:{sub_id}"),
                                    InlineKeyboardButton(text="✍️ Tahrirlash", callback_data=f"edit_subject:{sub_id}"),
                                    InlineKeyboardButton(text="🆕 Yangi mavzu qo'shish",
                                                         callback_data=f"add_topic:{sub_id}")
                                ]
                            ]
        )

        await callback.message.edit_text(
            f"Fan: {topics[0].subject.title if topics else 'Tanlangan fan'}\nMavzular:",
            reply_markup=kb
        )


@dp.callback_query(F.data.startswith("sub:"))
async def choose_subject(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split(":")[1])

    # Tanlangan fan nomini state-ga saqlaymiz
    async with get_session() as session:
        subject = await crud.get_subject_by_id(session, sub_id)
        topics = await crud.list_topics_by_subject(session, sub_id)

    if not topics:
        await callback.message.answer("Bu fandagi mavzular mavjud emas.")
        return

    # Inline keyboard tepadan pastga joylash
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text=t.title, callback_data=f"topic:{t.id}")]  # har bir row bitta button
            for t in topics
        ]
    )

    # Xabar matni: tanlangan fanni ko‘rsatish
    text = f"Fan: <b>{subject.title}</b>\n\nMavzuni tanlang:"

    await callback.message.answer(text, reply_markup=kb)


# 1️⃣ 📕 Fanlar ro'yxati
@dp.message(F.text == "📕 Fanlar ro'yxati")
async def list_subjects_handler(message: Message):
    async with AsyncSessionLocal() as session:
        if not await is_admin(message.from_user.id):
            await message.answer("Siz admin emassiz.")
            return

        # Barcha subjectlarni olish
        result = await session.execute(select(Subject))
        subjects = result.scalars().all()

    # Inline keyboard yaratish
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text=sub.title, callback_data=f"subject:{sub.id}")] for sub in subjects
    ])
    await message.answer("Fanlar ro'yxati:", reply_markup=kb)


# 2️⃣ Subject tanlanganda → topiclar va admin tugmalar
@dp.callback_query(F.data.startswith("subject:"))
async def subject_selected(callback: CallbackQuery):
    sub_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        # Tanlangan fan uchun topiclarni olish
        result = await session.execute(
            select(Topic).where(Topic.subject_id == sub_id).options(selectinload(Topic.subject))
        )
        topics = result.scalars().all()

    # Topiclar uchun inline tugmalar
    kb_buttons = [[InlineKeyboardButton(text=t.title, callback_data=f"topic:{t.id}")] for t in topics]

    # Admin action buttons
    admin_buttons = [
        InlineKeyboardButton(text="🗑 Fanni o'chirish", callback_data=f"delete_subject:{sub_id}"),
        InlineKeyboardButton(text="✍️ Fanni tahrirlash", callback_data=f"edit_subject:{sub_id}"),
        InlineKeyboardButton(text="🆕 Yangi dars qo'shish", callback_data=f"add_topic:{sub_id}")
    ]

    kb_buttons.append(admin_buttons)

    kb = InlineKeyboardMarkup(inline_keyboard=kb_buttons)

    await callback.message.edit_text(
        f"Fan: {topics[0].subject.title if topics else 'Tanlangan fan'}\nMavzular:",
        reply_markup=kb
    )


# 2️⃣ Subject tanlanadi → mavzular chiqadi + admin buttonlar
@dp.callback_query(F.data.startswith("subject:"))
async def subject_selected(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        topics = await crud.list_topics_by_subject(session, sub_id)

        kb = InlineKeyboardBuilder()
        for t in topics:
            kb.button(text=t.title, callback_data=f"topic:{t.id}")

        # Admin action tugmalari
        kb.button(text="O'chirish", callback_data=f"delete_subject:{sub_id}")
        kb.button(text="Tahrirlash", callback_data=f"edit_subject:{sub_id}")
        kb.button(text="Yangi mavzu qo'shish", callback_data=f"add_topic:{sub_id}")

        await callback.message.edit_text(
            f"Fan: {topics[0].subject.title if topics else 'Tanlangan fan'}\nMavzular:",
            reply_markup=kb.as_markup()
        )


# 3️⃣ Delete Subject
# 1️⃣ O'chirish tugmasini bosganda confirmation
@dp.callback_query(F.data.startswith("delete_subject:"))
async def delete_subject_confirm(callback: CallbackQuery):
    sub_id = int(callback.data.split(":")[1])

    # Inline tugmalar: Ha / Yo'q
    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(text="✅ Ha", callback_data=f"confirm_delete_subject:{sub_id}"),
            InlineKeyboardButton(text="❌ Yo'q", callback_data="cancel_delete")
        ]
    ])

    await callback.message.edit_text("Rostan o'chirmoqchimisiz?", reply_markup=kb)


# 2️⃣ Tasdiqlash / Bekor qilish
@dp.callback_query(F.data.startswith("confirm_delete_subject:"))
async def confirm_delete_subject(callback: CallbackQuery):
    sub_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        # Subjectni va unga tegishli topiclarni o'chirish
        await crud.delete_subject(session, sub_id)
        await session.commit()

    await callback.message.edit_text("Fan va unga tegishli mavzular o'chirildi ✅")


@dp.callback_query(F.data == "cancel_delete")
async def cancel_delete(callback: CallbackQuery):
    await callback.message.edit_text("O'chirish bekor qilindi ❌")


# 4️⃣ Edit Subject — FSM boshlash
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup


@dp.callback_query(F.data.startswith("edit_subject:"))
async def edit_subject_cb(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split(":")[1])

    if not await is_admin(callback.from_user.id):
        await callback.message.answer("Siz admin emassiz.")
        return

    # session bilan ishlash
    async with get_session() as session:
        subject = await crud.get_subject(session, sub_id)

    if not subject:
        await callback.message.answer("Bu fan topilmadi.")
        return

    # Inline keyboard: bekor qilish tugmasi
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_edit_subject")]
        ]
    )

    # hozirgi nomni ko‘rsatish va yangi nom so‘rash
    await callback.message.answer(
        f"Hozirgi nom: <b>{subject.title}</b>\nYangi nom kiriting:",
        reply_markup=kb
    )

    # state-ni o‘rnatish va subject_id saqlash
    await state.update_data(subject_id=sub_id)
    await state.set_state(TopicStates.editing_subject)


# Yangi nom kelganda ishlaydigan handler
# 5️⃣ Edit Subject — nom qabul qilish
@dp.message(TopicStates.editing_subject)
async def receive_new_subject_name(message: Message, state: FSMContext):
    data = await state.get_data()
    sub_id = data.get("subject_id")
    new_title = message.text

    async with AsyncSessionLocal() as session:
        subject = await crud.edit_subject(session, sub_id, new_title)
    await message.answer(f"Fan nomi yangilandi: {subject.title}")
    await state.clear()


# Bekor qilish tugmasi
@dp.callback_query(F.data == "cancel_edit_subject", StateFilter(TopicStates.editing_subject))
async def cancel_edit_subject_cb(callback: CallbackQuery, state: FSMContext):
    await callback.message.answer("❌ Fan nomini tahrirlash bekor qilindi.")
    await state.clear()


# 6️⃣ Add Topic — FSM boshlash
@dp.callback_query(F.data.startswith("add_topic:"))
async def add_topic_cb(callback: CallbackQuery, state: FSMContext):
    sub_id = int(callback.data.split(":")[1])
    if not await is_admin(callback.from_user.id):
        await callback.message.answer("Siz admin emassiz.")
        return

    await state.update_data(subject_id=sub_id)
    await state.set_state(TopicStates.adding_topic)
    await callback.message.answer("Yangi mavzu nomini kiriting:")


# 7️⃣ Add Topic — nom qabul qilish
@dp.message(TopicStates.adding_topic)
async def receive_topic_title(message: Message, state: FSMContext):
    data = await state.get_data()
    sub_id = data.get("subject_id")
    title = message.text

    async with AsyncSessionLocal() as session:
        topic = await crud.create_topic(session, title, sub_id)
    await message.answer(f"Mavzu yaratildi: {topic.title}")
    await state.clear()


@dp.callback_query(F.data.startswith("topic:"))
async def choose_topic(callback: CallbackQuery):
    topic_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        quizzes = await crud.list_quizzes_by_topic(session, topic_id)

    if not quizzes:
        await callback.message.edit_text("Bu mavzuda testlar yo‘q.")
        return

    kb = InlineKeyboardBuilder()

    if await is_admin(callback.from_user.id):
        # 👑 ADMIN
        for q in quizzes:
            kb.button(
                text=f"⚙️ {q.title}",
                callback_data=f"manage_quiz:{q.id}"
            )
        kb.button(text="➕ Yangi test yaratish", callback_data="create_new_quiz")

        await callback.message.edit_text(
            "⚙️ Testlarni boshqarish:",
            reply_markup=kb.as_markup()
        )

    else:
        # 🎓 STUDENT
        text = "📝 Mavjud testlar:\n\n"
        for q in quizzes:
            text += f"• {q.title}\n"

        kb = InlineKeyboardBuilder()
        for q in quizzes:
            kb.button(
                text=f"▶️ {q.title}",
                callback_data=f"start_quiz:{q.id}"
            )

        await callback.message.edit_text(
            text,
            reply_markup=kb.as_markup()
        )


async def send_question(message: Message, question, index, total):
    text = f"❓ Savol {index}/{total}\n\n{question.text}"

    kb = InlineKeyboardBuilder()
    for opt in question.options:
        kb.button(
            text=opt.text,
            callback_data=f"answer:{opt.id}"
        )

    await message.edit_text(text, reply_markup=kb.as_markup())


async def send_quiz_poll(
        message: Message,
        question: Question,
        index: int,
        total: int
):
    options = [opt.text for opt in question.options]
    correct_index = next(
        i for i, o in enumerate(question.options) if o.is_correct
    )

    poll = await message.answer_poll(
        question=f"📝 Savol {index}/{total}\n{question.text}",
        options=options,
        type="quiz",
        correct_option_id=correct_index,
        is_anonymous=True
    )

    return poll.poll.id


@dp.callback_query(F.data.in_(["quiz_next", "quiz_prev"]))
async def quiz_navigation(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()

    questions = data["questions"]
    current = data["current"]

    if callback.data == "quiz_next" and current < len(questions) - 1:
        current += 1
    elif callback.data == "quiz_prev" and current > 0:
        current -= 1

    await state.update_data(current=current)

    async with AsyncSessionLocal() as session:
        question = await crud.get_question_with_options(
            session,
            questions[current]
        )

    await send_question_poll(
        callback.message,
        question,
        current + 1,
        len(questions)
    )


@dp.callback_query(F.data == "quiz_finish")
async def finish_quiz(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    answers = data.get("answers", {})
    total = len(data["questions"])

    correct = 0
    async with AsyncSessionLocal() as session:
        for q_id, opt_idx in answers.items():
            q = await session.get(Question, q_id)
            await session.refresh(q, ["options"])
            if q.options[opt_idx].is_correct:
                correct += 1

    await callback.message.answer(
        "🏁 Test yakunlandi\n\n"
        f"📊 Jami savollar: {total}\n"
        f"✍️ Javob berilgan: {len(answers)}\n"
        f"✅ To‘g‘ri: {correct}\n"
        f"❌ Xato: {len(answers) - correct}"
    )

    await state.clear()


@dp.callback_query(F.data == "quiz_finish_yes")
async def finish_quiz(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    answers = data.get("answers", {})
    questions = data["questions"]

    total = len(questions)
    answered = len(answers)

    correct = 0
    async with AsyncSessionLocal() as session:
        for q_id, opt_index in answers.items():
            q = await crud.get_question_with_options(session, q_id)
            if q.options[opt_index].is_correct:
                correct += 1

    wrong = answered - correct

    await callback.message.answer(
        "🏁 Test yakunlandi!\n\n"
        f"📊 Jami savollar: {total}\n"
        f"✍️ Javob berilgan: {answered}\n"
        f"✅ To‘g‘ri: {correct}\n"
        f"❌ Xato: {wrong}"
    )

    await state.clear()


@dp.callback_query(F.data.startswith("start_quiz:"))
async def start_quiz(callback: CallbackQuery, state: FSMContext):
    quiz_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        quiz = await crud.get_quiz_with_questions(session, quiz_id)

    questions = quiz.questions

    await state.set_state(QuizSolveState.solving)
    await state.update_data(
        quiz_id=quiz_id,
        questions=[q.id for q in questions],
        current=0,
        answers={}
    )

    await send_question_poll(callback.message, questions[0], 1, len(questions))
    await callback.message.answer(
        "⬇️ Test boshlandi",
        reply_markup=quiz_nav_keyboard()
    )


async def send_question_poll(message, question, index, total):
    options = [o.text for o in question.options]
    correct_index = next(
        i for i, o in enumerate(question.options) if o.is_correct
    )

    await message.answer_poll(
        question=f"📝 {index}/{total}\n{question.text}",
        options=options,
        type="quiz",
        correct_option_id=correct_index,
        is_anonymous=True
    )


@dp.poll_answer()
async def poll_answer_handler(poll_answer: PollAnswer, state: FSMContext):
    data = await state.get_data()
    if not data:
        return

    current = data["current"]
    question_id = data["questions"][current]

    answers = data.get("answers", {})
    answers[question_id] = poll_answer.option_ids[0]

    await state.update_data(answers=answers)


@dp.callback_query(F.data.in_(["quiz_next", "quiz_prev"]))
async def quiz_nav(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()
    current = data["current"]
    questions = data["questions"]

    if callback.data == "quiz_next" and current < len(questions) - 1:
        current += 1
    elif callback.data == "quiz_prev" and current > 0:
        current -= 1

    await state.update_data(current=current)

    async with AsyncSessionLocal() as session:
        q = await session.get(Question, questions[current])
        await session.refresh(q, ["options"])

    await send_question_poll(
        callback.message,
        q,
        current + 1,
        len(questions)
    )


# simple helper to wait for poll answer for a specific user & poll_id
async def wait_for_poll_answer(user_id: int, poll_id: str, timeout: int = 60):
    fut = asyncio.get_event_loop().create_future()

    async def _handler(event: PollAnswer):
        if event.poll_id == poll_id and event.user.id == user_id:
            if not fut.done():
                fut.set_result(event)

    dp.message.register(lambda m: None)  # noop to keep dp active
    dp.poll_answer.register(_handler)
    try:
        return await asyncio.wait_for(fut, timeout=timeout)
    except asyncio.TimeoutError:
        return None
    finally:
        # cannot unregister easily in aiogram 3; in production keep a better registry
        pass


# 🧑‍💻 Test yaratish
# 1️⃣ Admin Create Quiz start
@dp.message(F.text == "🧑‍💻 Test yaratish")
async def admin_create_quiz(message: Message, state: FSMContext):
    async with AsyncSessionLocal() as session:
        subjects = await crud.list_subjects(session)

    kb = InlineKeyboardBuilder()
    for s in subjects:
        kb.button(text=s.title, callback_data=f"quiz_subject:{s.id}")

    await message.answer("📘 Fanni tanlang:", reply_markup=kb.as_markup())
    await state.set_state(CreateQuizState.choosing_subject)


# 2️⃣ Fan tanlash
@dp.callback_query(
    StateFilter(CreateQuizState.choosing_subject),
    F.data.startswith("quiz_subject:")
)
async def choose_subject_for_quiz(callback: CallbackQuery, state: FSMContext):
    subject_id = int(callback.data.split(":")[1])
    await state.update_data(subject_id=subject_id)

    async with AsyncSessionLocal() as session:
        topics = await crud.list_topics_by_subject(session, subject_id)

    kb = InlineKeyboardBuilder()

    # Har bir button alohida qatorga
    for t in topics:
        kb.button(text=t.title, callback_data=f"quiz_topic:{t.id}")

    kb.adjust(1)  # 1 row-ga 1 ta button, vertikal ko'rinish

    await callback.message.edit_text(
        "📚 Mavzuni tanlang:",
        reply_markup=kb.as_markup()
    )
    await state.set_state(CreateQuizState.choosing_topic)


# 3️⃣ Mavzu tanlash
@dp.callback_query(
    StateFilter(CreateQuizState.choosing_topic),
    F.data.startswith("quiz_topic:")
)
async def choose_topic_for_quiz(callback: CallbackQuery, state: FSMContext):
    topic_id = int(callback.data.split(":")[1])
    await state.update_data(topic_id=topic_id)

    async with AsyncSessionLocal() as session:
        quizzes = await crud.list_quizzes_by_topic(session, topic_id)

    kb = InlineKeyboardBuilder()

    for q in quizzes:
        kb.button(
            text=f"📝 {q.title}",
            callback_data=f"manage_quiz:{q.id}"
        )

    kb.button(
        text="➕ Yangi test yaratish",
        callback_data="create_new_quiz"
    )

    # 🔽 HAR BIR BUTTON ALOHIDA QATORDA
    kb.adjust(1)

    await callback.message.edit_text(
        "🧪 Ushbu mavzu bo‘yicha testlar:",
        reply_markup=kb.as_markup()
    )


@dp.callback_query(F.data == "create_new_quiz")
async def ask_quiz_title(callback: CallbackQuery, state: FSMContext):
    kb = ReplyKeyboardMarkup(
        keyboard=[[KeyboardButton(text="❌ Bekor qilish")]],
        resize_keyboard=True
    )

    await state.set_state(CreateQuizState.entering_quiz_title)

    await callback.message.answer(
        "📝 Test nomini kiriting:",
        reply_markup=kb
    )

    await callback.answer()


@dp.message(F.text == "❌ Bekor qilish")
async def cancel_quiz_create(message: Message, state: FSMContext):
    await state.clear()
    await message.answer(
        "❌ Test yaratish bekor qilindi",
        reply_markup=ReplyKeyboardRemove()
    )


# edit

@dp.callback_query(F.data.startswith("edit_quiz:"))
async def edit_quiz_name(callback: CallbackQuery, state: FSMContext):
    quiz_id = int(callback.data.split(":")[1])

    # Quizni bazadan olish
    async with AsyncSessionLocal() as session:
        quiz = await crud.get_quiz_by_id(session, quiz_id)
        question_count = await crud.count_questions(session, quiz_id)

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_edit_quiz")]
    ])

    await callback.message.edit_text(
        f"✏️ Test nomini tahrirlash\n\n"
        f"Hozirgi test nomi: <b>{quiz.title}</b>\n"
        f"Savollar soni: {question_count}\n\n"
        f"Iltimos, yangi test nomini kiriting:",
        reply_markup=kb
    )

    # State saqlaymiz, qaysi test tahrirlanayotganini
    await state.update_data(edit_quiz_id=quiz_id)
    await state.set_state(CreateQuizState.entering_quiz_title)


@dp.callback_query(F.data == "cancel_edit_quiz")
async def cancel_edit_quiz(callback: CallbackQuery, state: FSMContext):
    await state.clear()
    await callback.message.edit_text("❌ Test nomini tahrirlash bekor qilindi.")


@dp.message(StateFilter(CreateQuizState.entering_quiz_title))
async def receive_new_quiz_title(message: Message, state: FSMContext):
    data = await state.get_data()
    quiz_id = data.get("edit_quiz_id")
    if not quiz_id:
        await message.answer("❌ Xatolik yuz berdi. Iltimos qaytadan urinib ko‘ring.")
        return

    new_title = message.text.strip()
    async with AsyncSessionLocal() as session:
        quiz = await crud.update_quiz_title(session, quiz_id, new_title)

    await message.answer(f"✅ Test nomi yangilandi: <b>{quiz.title}</b>")
    await state.clear()


@dp.message(StateFilter(CreateQuizState.entering_quiz_title))
async def save_quiz_title(message: Message, state: FSMContext):
    data = await state.get_data()
    topic_id = data["topic_id"]

    async with AsyncSessionLocal() as session:
        quiz = await crud.create_quiz(session, topic_id, message.text)

    await message.answer(
        f"✅ Test yaratildi: <b>{quiz.title}</b>\n\n"
        "Endi savol qo‘shishingiz mumkin"
    )
    await state.clear()


@dp.callback_query(F.data.startswith("manage_quiz:"))
async def manage_quiz(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    if not await is_admin(callback.from_user.id):
        await callback.answer("Ruxsat yo‘q", show_alert=True)
        return

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👀 Savollarni ko‘rish", callback_data=f"view_questions:{quiz_id}")],
        [InlineKeyboardButton(text="➕ Savol qo‘shish", callback_data=f"add_question:{quiz_id}")],
        [InlineKeyboardButton(text="✏️ Test nomini tahrirlash", callback_data=f"edit_quiz:{quiz_id}")],
        [InlineKeyboardButton(text="🗑 Testni o‘chirish", callback_data=f"delete_quiz:{quiz_id}")]
    ])

    await callback.message.edit_text("⚙️ Test boshqaruvi:", reply_markup=kb)


@dp.callback_query(F.data.startswith("view_questions:"))
async def view_questions(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        questions = await crud.get_questions_with_options(session, quiz_id)

    if not questions:
        await callback.message.edit_text("❌ Bu testda hali savollar yo‘q.")
        return

    text = "📋 <b>Test savollari:</b>\n\n"

    for i, q in enumerate(questions, start=1):
        text += f"<b>{i}. {q.text}</b>\n"

        for opt in q.options:
            if opt.is_correct:
                text += f"✅ {opt.text}\n"
            else:
                text += f"▫️ {opt.text}\n"

        text += "\n"

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="⬅️ Orqaga", callback_data=f"manage_quiz:{quiz_id}")]
    ])

    await callback.message.edit_text(text, reply_markup=kb)


# 1️⃣ Savol matnini so'rash
@dp.callback_query(F.data.startswith("add_question:"))
async def ask_question_text(callback: CallbackQuery, state: FSMContext):
    quiz_id = int(callback.data.split(":")[1])
    await state.update_data(quiz_id=quiz_id)

    await callback.message.edit_text("📝 Savol matnini kiriting:")
    await state.set_state(CreateQuizState.entering_question)


# 2️⃣ Savol matnini qabul qilish va state ga saqlash
@dp.message(StateFilter(CreateQuizState.entering_question))
async def receive_question_text(message: Message, state: FSMContext):
    await state.update_data(question_text=message.text)  # ❗ Bu qator kerak
    await message.answer("🔢 Nechta variant bo‘ladi?")
    await state.set_state(CreateQuizState.entering_options_count)


# 3️⃣ Variantlar sonini kiritish
@dp.message(StateFilter(CreateQuizState.entering_options_count))
async def receive_options_count(message: Message, state: FSMContext):
    count = int(message.text)
    await state.update_data(options_count=count, options=[])
    await message.answer(f"📌 {count} ta variantni ketma-ket yozing (har birini alohida xabarda):")
    await state.set_state(CreateQuizState.entering_options)


# 4️⃣ Variantlarni kiritish
@dp.message(StateFilter(CreateQuizState.entering_options))
async def receive_option(message: Message, state: FSMContext):
    data = await state.get_data()
    options = data.get("options", [])
    options.append(message.text)
    await state.update_data(options=options)

    if len(options) < data["options_count"]:
        await message.answer(f"✅ Variant saqlandi. {data['options_count'] - len(options)} ta qolmoqda.")
    else:
        # Variantlar tugadi, so‘ng to‘g‘ri javobni so‘rash
        kb = InlineKeyboardMarkup(
            inline_keyboard=[[InlineKeyboardButton(text=opt, callback_data=f"correct_option:{i}")] for i, opt in
                             enumerate(options)]
        )
        await message.answer("✅ To‘g‘ri javobni tanlang:", reply_markup=kb)
        await state.set_state(CreateQuizState.entering_correct_option)


# 5️⃣ To‘g‘ri javobni belgilash
@dp.callback_query(F.data.startswith("correct_option:"))
async def select_correct_option(callback: CallbackQuery, state: FSMContext):
    correct_index = int(callback.data.split(":")[1])
    data = await state.get_data()
    quiz_id = data["quiz_id"]
    question_text = data["question_text"]
    options = data["options"]

    async with AsyncSessionLocal() as session:
        # Savolni saqlash
        question = await crud.create_question(session=session, quiz_id=quiz_id, text=question_text)
        # Variantlarni saqlash va to‘g‘ri javobni belgilash
        for i, opt_text in enumerate(options):
            await crud.create_option(session=session, question_id=question.id, text=opt_text,
                                     is_correct=(i == correct_index))

    await callback.message.edit_text("✅ Savol va variantlar saqlandi.")
    # Agar xohlasa yangi savol qo‘shish
    kb = InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="➕ Yangi savol qo‘shish", callback_data=f"add_question:{quiz_id}")],
            [InlineKeyboardButton(text="⬅️ Test boshqaruviga qaytish", callback_data=f"manage_quiz:{quiz_id}")]
        ]
    )
    await callback.message.answer("⚙️ Test boshqaruvi:", reply_markup=kb)
    await state.clear()


@dp.callback_query(F.data.startswith("set_correct:"))
async def set_correct_answer(callback: CallbackQuery, state: FSMContext):
    opt_id = int(callback.data.split(":")[1])

    data = await state.get_data()
    data["correct_option_id"] = opt_id
    await state.update_data(**data)

    await callback.message.edit_reply_markup(
        reply_markup=options_keyboard(
            data["options"],
            correct_id=opt_id
        )
    )


# 4️⃣ Savol kiritish
@dp.message(StateFilter(CreateQuizState.entering_question))
async def receive_quiz_question(message: Message, state: FSMContext):
    data = await state.get_data()
    topic_id = data.get("topic_id")
    title = message.text  # foydalanuvchi kiritgan quiz nomi

    async with AsyncSessionLocal() as session:
        quiz = await crud.create_quiz(session, topic_id, title)

    await message.answer(f"Test yaratildi: {quiz.title}")
    await state.clear()


@dp.callback_query(F.data.startswith("delete_quiz:"))
async def ask_delete_quiz(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [
            InlineKeyboardButton(
                text="✅ Ha, o‘chir",
                callback_data=f"confirm_delete_quiz:{quiz_id}"
            ),
            InlineKeyboardButton(
                text="❌ Yo‘q",
                callback_data=f"cancel_delete_quiz:{quiz_id}"
            )
        ]
    ])

    await callback.message.edit_text(
        "⚠️ Rostdan ham bu testni o‘chirmoqchimisiz?\n\n"
        "❗ Test bilan birga barcha savollar ham o‘chadi!",
        reply_markup=kb
    )

    await callback.answer()


@dp.callback_query(F.data.startswith("confirm_delete_quiz:"))
async def confirm_delete_quiz(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        quiz = await session.get(Quiz, quiz_id)

        if not quiz:
            await callback.message.edit_text("❌ Test topilmadi")
            return

        await session.delete(quiz)
        await session.commit()

    await callback.message.edit_text("🗑 Test muvaffaqiyatli o‘chirildi")

    await callback.answer()


@dp.callback_query(F.data.startswith("cancel_delete_quiz:"))
async def cancel_delete_quiz(callback: CallbackQuery):
    quiz_id = int(callback.data.split(":")[1])

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(text="👀 Savollarni ko‘rish", callback_data=f"view_questions:{quiz_id}")],
        [InlineKeyboardButton(text="➕ Savol qo‘shish", callback_data=f"add_question:{quiz_id}")],
        [InlineKeyboardButton(text="✏️ Test nomini tahrirlash", callback_data=f"edit_quiz:{quiz_id}")],
        [InlineKeyboardButton(text="🗑 Testni o‘chirish", callback_data=f"delete_quiz:{quiz_id}")]
    ])

    await callback.message.edit_text(
        "⚙️ Testni boshqarish:",
        reply_markup=kb
    )

    await callback.answer()


# 5️⃣ Student mavzuni tanlab testlarni ko‘rish
@dp.callback_query(F.data.startswith("topic:"))
async def choose_topic_student(callback: CallbackQuery):
    topic_id = int(callback.data.split(":")[1])
    async with AsyncSessionLocal() as session:
        quizzes = await crud.list_quizzes_by_topic(session, topic_id)

    if not quizzes:
        await callback.message.answer("Bu mavzuda testlar mavjud emas.")
        return

    kb = InlineKeyboardMarkup(
        inline_keyboard=[[InlineKeyboardButton(text=q.question, callback_data=f"quiz:{q.id}")] for q in quizzes]
    )
    await callback.message.answer("Testlar:", reply_markup=kb)


@dp.callback_query(F.data.startswith("quiz:"))
async def start_quiz(callback: CallbackQuery, state: FSMContext):
    quiz_id = int(callback.data.split(":")[1])

    async with AsyncSessionLocal() as session:
        quiz = await crud.get_quiz_with_questions(session, quiz_id)

    if not quiz or not quiz.questions:
        await callback.message.answer("Bu testda savollar yo‘q.")
        return

    question_ids = [q.id for q in quiz.questions]

    await state.update_data(
        quiz_id=quiz_id,
        questions=question_ids,
        current=0,
        answers={}
    )

    await send_question_poll(
        callback.message,
        quiz.questions[0],
        1,
        len(quiz.questions)
    )


@dp.callback_query(F.data.startswith("add_question:"))
async def add_question_start(callback: CallbackQuery, state: FSMContext):
    quiz_id = int(callback.data.split(":")[1])
    await state.update_data(quiz_id=quiz_id)

    await callback.message.answer("❓ Savol matnini kiriting:")
    await state.set_state(QuestionState.entering_question_text)


@dp.message(StateFilter(QuestionState.entering_question_text))
async def receive_question_text(message: Message, state: FSMContext):
    await state.update_data(question_text=message.text)

    await message.answer("🔢 Nechta variant (option) bo‘lsin? (masalan: 4)")
    await state.set_state(QuestionState.entering_option_count)


@dp.message(StateFilter(QuestionState.entering_option_count))
async def receive_option_count(message: Message, state: FSMContext):
    if not message.text.isdigit() or int(message.text) < 2:
        await message.answer("❌ Kamida 2 ta variant bo‘lishi kerak.")
        return

    await state.update_data(
        option_count=int(message.text),
        options=[],
        option_index=1
    )

    await message.answer("✏️ 1-variantni kiriting:")
    await state.set_state(QuestionState.entering_option_text)


@dp.message(StateFilter(QuestionState.entering_option_text))
async def receive_option_text(message: Message, state: FSMContext):
    data = await state.get_data()

    options = data["options"]
    options.append(message.text)

    option_index = data["option_index"]
    option_count = data["option_count"]

    await state.update_data(
        options=options,
        option_index=option_index + 1
    )

    if option_index < option_count:
        await message.answer(f"✏️ {option_index + 1}-variantni kiriting:")
    else:
        text = "📋 Variantlar:\n\n"
        for i, opt in enumerate(options, 1):
            text += f"{i}. {opt}\n"

        kb = InlineKeyboardMarkup(inline_keyboard=[
            [
                InlineKeyboardButton(text="✅ Tasdiqlash", callback_data="confirm_options"),
                InlineKeyboardButton(text="❌ Bekor qilish", callback_data="cancel_question")
            ]
        ])

        await message.answer(text, reply_markup=kb)
        await state.set_state(QuestionState.confirm_options)


@dp.callback_query(StateFilter(QuestionState.confirm_options), F.data == "confirm_options")
async def confirm_options(callback: CallbackQuery, state: FSMContext):
    data = await state.get_data()

    kb = InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text=f"{i + 1}",
            callback_data=f"correct_option:{i}"
        )]
        for i in range(len(data["options"]))
    ])

    await callback.message.answer(
        "✅ To‘g‘ri javobni tanlang:",
        reply_markup=kb
    )
    await state.set_state(QuestionState.choose_correct_option)


@dp.callback_query(
    StateFilter(QuestionState.choose_correct_option),
    F.data.startswith("correct_option:")
)
async def save_question(callback: CallbackQuery, state: FSMContext):
    correct_index = int(callback.data.split(":")[1])
    data = await state.get_data()

    async with AsyncSessionLocal() as session:
        question = await crud.create_question(
            session,
            quiz_id=data["quiz_id"],
            text=data["question_text"]
        )

        for i, opt_text in enumerate(data["options"]):
            await crud.create_option(
                session,
                question_id=question.id,
                text=opt_text,
                is_correct=(i == correct_index)
            )

    await callback.message.answer("✅ Savol muvaffaqiyatli qo‘shildi")
    await state.clear()


# /create test

async def main():
    # command add
    await bot.set_my_commands([
        BotCommand(command="start", description="🚀 Start the bot"),
        BotCommand(command="admin", description="🤵‍♂️ Admin panel"),
        BotCommand(command="student", description="🎓 Student panel")
    ])
    await on_startup()
    await dp.start_polling(bot)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    asyncio.run(main())
