import asyncio
import logging
import smtplib
import ssl
from datetime import UTC, datetime
from email.message import EmailMessage
from typing import Protocol
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.models.attempt import Attempt
from app.models.certificate import Certificate
from app.models.enums import AttemptStatus, NotificationEventType, NotificationStatus
from app.models.notification import NotificationLog
from app.models.quiz import QuizVersion
from app.models.user import User

logger = logging.getLogger(__name__)


class EmailSender(Protocol):
    async def send(self, recipient: str, subject: str, body: str) -> None: ...


class ConsoleEmailSender:
    async def send(self, recipient: str, subject: str, body: str) -> None:
        logger.info(
            "email_notification",
            extra={"recipient_email": recipient, "subject": subject},
        )


class SmtpEmailSender:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings

    async def send(self, recipient: str, subject: str, body: str) -> None:
        await asyncio.to_thread(self._send_sync, recipient, subject, body)

    def _send_sync(self, recipient: str, subject: str, body: str) -> None:
        if not self._settings.smtp_host:
            raise ValueError("SMTP_HOST is required when EMAIL_BACKEND=smtp.")
        message = EmailMessage()
        message["From"] = self._settings.email_from
        message["To"] = recipient
        message["Subject"] = subject
        message.set_content(body)

        with smtplib.SMTP(self._settings.smtp_host, self._settings.smtp_port, timeout=15) as smtp:
            if self._settings.smtp_use_tls:
                smtp.starttls(context=ssl.create_default_context())
            if self._settings.smtp_username:
                if self._settings.smtp_password is None:
                    raise ValueError("SMTP_PASSWORD is required when SMTP_USERNAME is configured.")
                smtp.login(
                    self._settings.smtp_username,
                    self._settings.smtp_password.get_secret_value(),
                )
            smtp.send_message(message)


def get_email_sender(settings: Settings) -> EmailSender:
    if settings.email_backend == "smtp":
        return SmtpEmailSender(settings)
    return ConsoleEmailSender()


async def dispatch_notification(
    session: AsyncSession,
    settings: Settings,
    user: User,
    event_type: NotificationEventType,
    subject: str,
    body: str,
    *,
    attempt_id: UUID | None = None,
) -> None:
    if attempt_id is not None:
        existing_id = await session.scalar(
            select(NotificationLog.id).where(
                NotificationLog.attempt_id == attempt_id,
                NotificationLog.event_type == event_type,
            )
        )
        if existing_id is not None:
            return

    notification = NotificationLog(
        user_id=user.id,
        attempt_id=attempt_id,
        event_type=event_type,
        recipient_email=user.email,
        status=NotificationStatus.SKIPPED,
        sent_at=datetime.now(UTC),
    )
    try:
        async with session.begin_nested():
            session.add(notification)
            await session.flush()
        await session.commit()
    except IntegrityError:
        await session.rollback()
        if attempt_id is not None:
            duplicate = await session.scalar(
                select(NotificationLog.id).where(
                    NotificationLog.attempt_id == attempt_id,
                    NotificationLog.event_type == event_type,
                )
            )
            if duplicate is not None:
                return
        raise

    try:
        await get_email_sender(settings).send(user.email, subject, body)
    except Exception as exc:
        logger.exception(
            "email_notification_failed",
            extra={"event_type": event_type.value, "error_type": type(exc).__name__},
        )
        notification.status = NotificationStatus.FAILED
        notification.error_message = type(exc).__name__
    else:
        notification.status = NotificationStatus.SENT
        notification.error_message = None
    notification.sent_at = datetime.now(UTC)
    await session.commit()


async def dispatch_attempt_notifications(
    session: AsyncSession,
    settings: Settings,
    attempt_id: UUID,
) -> None:
    try:
        row = (
            await session.execute(
                select(Attempt, User, QuizVersion)
                .join(User, User.id == Attempt.user_id)
                .join(QuizVersion, QuizVersion.id == Attempt.quiz_version_id)
                .where(Attempt.id == attempt_id)
            )
        ).one_or_none()
        if row is None:
            return
        attempt, user, version = row
        if attempt.status not in {AttemptStatus.COMPLETED, AttemptStatus.EXPIRED}:
            return

        await dispatch_notification(
            session,
            settings,
            user,
            NotificationEventType.QUIZ_COMPLETED,
            f"Quiz result: {version.title}",
            (
                f"You completed {version.title}.\n"
                f"Score: {attempt.score} / {attempt.total_marks}\n"
                f"Result: {attempt.percentage}%"
            ),
            attempt_id=attempt.id,
        )

        certificate = await session.scalar(
            select(Certificate).where(Certificate.attempt_id == attempt.id)
        )
        if certificate is not None:
            await dispatch_notification(
                session,
                settings,
                user,
                NotificationEventType.CERTIFICATE_EARNED,
                f"Certificate earned: {version.title}",
                (
                    f"You passed {version.title} and earned a certificate.\n"
                    f"Verification code: {certificate.verification_code}"
                ),
                attempt_id=attempt.id,
            )
    except Exception:
        await session.rollback()
        logger.exception(
            "attempt_notifications_failed",
            extra={"attempt_id": str(attempt_id)},
        )
