# python
from sqlalchemy import select, delete, update, func
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from models import User, Subject, Topic, Quiz, Question, Option, Result


# user helpers
async def get_user_by_telegram(session, tg_id: int):
    result = await session.execute(select(User).where(User.telegram_id == tg_id))
    return result.scalars().first()


async def create_user(session: AsyncSession, telegram_id: int, phone: str | None = None):
    existing_user = await session.scalar(select(User).where(User.telegram_id == telegram_id))
    if existing_user:
        return existing_user  # Agar foydalanuvchi mavjud bo'lsa, uni qaytarish

    user = User(telegram_id=telegram_id, phone=phone)
    session.add(user)
    await session.commit()
    await session.refresh(user)
    return user


# subject crud
async def create_subject(session: AsyncSession, title: str):
    s = Subject(title=title)
    session.add(s)
    await session.commit()
    await session.refresh(s)
    return s


async def list_subjects(session):
    result = await session.execute(select(Subject))
    return result.scalars().all()


async def list_topics_by_subject(session, subject_id: int):
    q = await session.execute(
        select(Topic)
        .where(Topic.subject_id == subject_id)
        .options(selectinload(Topic.subject))
    )
    return q.scalars().all()


async def create_topic(session: AsyncSession, title: str, subject_id: int):
    new_topic = Topic(title=title, subject_id=subject_id)
    session.add(new_topic)
    await session.commit()
    await session.refresh(new_topic)
    return new_topic


async def delete_subject(session: AsyncSession, subject_id: int):
    subject = await session.get(Subject, subject_id)
    if subject:
        await session.delete(subject)
        await session.commit()


# Subject nomini tahrirlash
async def edit_subject(session: AsyncSession, subject_id: int, new_title: str):
    subject = await session.get(Subject, subject_id)
    if subject:
        subject.title = new_title
        await session.commit()
        await session.refresh(subject)
        return subject


async def create_quiz(session: AsyncSession, topic_id: int, title: str):
    quiz = Quiz(topic_id=topic_id, title=title)  # modeldagi maydon nomi bilan mos
    session.add(quiz)
    await session.commit()
    await session.refresh(quiz)
    return quiz


async def list_quizzes_by_topic(session, topic_id: int):
    result = await session.execute(
        select(Quiz)
        .where(Quiz.topic_id == topic_id)
        .options(selectinload(Quiz.questions))  # shu yerda savollarni oldindan yuklaymiz
    )
    return result.scalars().all()


async def get_questions_with_options(session, quiz_id: int):
    result = await session.execute(
        select(Question)
        .where(Question.quiz_id == quiz_id)
        .options(selectinload(Question.options))  # 🔥 TO‘G‘RI NOM
    )
    return result.scalars().all()


async def create_question(session: AsyncSession, quiz_id: int, text: str) -> Question:
    q = Question(quiz_id=quiz_id, text=text)
    session.add(q)
    await session.commit()
    await session.refresh(q)
    return q


async def create_option(session: AsyncSession, question_id: int, text: str, is_correct: bool = False) -> Option:
    opt = Option(question_id=question_id, text=text, is_correct=is_correct)
    session.add(opt)
    await session.commit()
    await session.refresh(opt)
    return opt


async def get_quiz_with_questions_count(session, quiz_id: int):
    result = await session.execute(
        select(
            Quiz,
            func.count(Question.id).label("questions_count")
        )
        .outerjoin(Question, Question.quiz_id == Quiz.id)
        .where(Quiz.id == quiz_id)
        .group_by(Quiz.id)
    )
    return result.first()


# testni olish
async def get_quiz_by_id(session, quiz_id):
    result = await session.get(Quiz, quiz_id)
    return result


# test nomini yangilash
async def update_quiz_title(session, quiz_id, new_title):
    quiz = await session.get(Quiz, quiz_id)
    quiz.title = new_title
    await session.commit()
    await session.refresh(quiz)
    return quiz


# testdagi savollar sonini olish
async def count_questions(session, quiz_id):
    result = await session.execute(
        select(func.count(Question.id)).where(Question.quiz_id == quiz_id)
    )
    return result.scalar()


async def get_topic(session, topic_id: int):
    result = await session.execute(select(Topic).where(Topic.id == topic_id))
    topic = result.scalar_one_or_none()
    return topic


async def get_subject_by_id(session: AsyncSession, subject_id: int):
    result = await session.execute(
        select(Subject).where(Subject.id == subject_id)
    )
    return result.scalar_one_or_none()


async def get_question_with_options(session, question_id: int):
    result = await session.execute(
        select(Question)
        .where(Question.id == question_id)
        .options(selectinload(Question.options))
    )
    return result.scalar_one_or_none()

async def get_quiz_with_questions(session, quiz_id: int):
    result = await session.execute(
        select(Quiz)
        .where(Quiz.id == quiz_id)
        .options(
            selectinload(Quiz.questions)
            .selectinload(Question.options)
        )
    )
    return result.scalar_one_or_none()

