# Seller-specific scripts

Размещайте только детерминированные преобразования конкретного бизнеса:
валидацию supplier-файлов, подготовку imports и внутренние mappings. Не
обращайтесь к кабинету напрямую и не храните секреты.
# Скрипты seller workspace

`business_chat.py` — gateway архива содержательных диалогов. Он сохраняет полный
redacted-текст в Data Platform/MinIO и возвращает идентификаторы треда и сообщений.

```bash
make chat-turn SUBJECT='Аудит товара' REQUEST=request.txt ANSWER=answer.txt \
  SOURCE_REF=conversation:2026-08-13:product-audit
```

Для явной обратной связи владельца:

```bash
make chat-feedback THREAD=<thread-id> FEEDBACK=feedback.txt \
  VERDICT=helpful TARGET_MESSAGE=<answer-message-id> \
  SOURCE_REF=conversation:2026-08-13:product-audit:feedback
```

`verdict` принимает `helpful`, `partly_helpful`, `not_helpful` или `incorrect`.
Recommendation, решение владельца, фактическое действие и измеренный outcome
по-прежнему записываются раздельно через Data Platform API.
