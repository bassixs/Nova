import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router';
import { useQueryClient } from '@tanstack/react-query';
import { ArrowLeftRight, MessageSquarePlus, RotateCw, X } from 'lucide-react';
import { api } from '@/api';
import type { ChatDetail } from '@/api/types';
import { isApiError } from '@/api/errors';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/states/EmptyState';
import { ErrorState } from '@/components/states/ErrorState';
import { describeError } from '@/lib/errorText';
import { queryKeys, useChat, useChats, useModels } from '@/state/queries';
import { useWorkspace } from '@/state/workspace';
import { ChatHistory } from './ChatHistory';
import { Composer, type ComposerHandle } from './Composer';
import { MessageList, MessageListSkeleton } from './MessageList';
import { ModelSelect } from './ModelSelect';
import { useChatStream } from './useChatStream';

const MODEL_KEY = 'novalab.modelCode';

const EXAMPLES = [
  'Составь структуру аналитической записки по внедрению ИИ в работу ведомства.',
  'Перепиши текст объявления короче и нейтральнее, сохранив факты.',
  'Предложи 5 тезисов к совещанию о цифровизации муниципальных услуг.',
];

export function ChatPage() {
  const { chatId } = useParams<{ chatId?: string }>();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const { current, workspaces, setCurrentId } = useWorkspace();
  const workspaceId = current?.id;

  const models = useModels();
  const textModels = useMemo(() => (models.data?.items ?? []).filter((m) => m.modality === 'text'), [models.data]);
  const chats = useChats(workspaceId);
  const chat = useChat(workspaceId, chatId);
  const { pending, sendError, send, stop, clearError } = useChatStream(workspaceId);

  const [draft, setDraft] = useState('');
  const [modelCode, setModelCode] = useState<string | undefined>(() => localStorage.getItem(MODEL_KEY) ?? undefined);
  const [creating, setCreating] = useState(false);
  const [createError, setCreateError] = useState<{ error: unknown; content: string } | null>(null);
  const composerRef = useRef<ComposerHandle>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  // Активная модель: модель открытого диалога → сохранённый выбор → первая доступная.
  useEffect(() => {
    if (!textModels.length) return;
    if (chat.data?.model_code && textModels.some((m) => m.code === chat.data.model_code)) {
      setModelCode(chat.data.model_code);
    } else if (!modelCode || !textModels.some((m) => m.code === modelCode)) {
      setModelCode(textModels[0]?.code);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [textModels, chat.data?.id]);

  // Уход в другой диалог — обрываем поток и сбрасываем ошибку отправки.
  useEffect(() => {
    if (pending && pending.chatId !== chatId) stop();
    if (sendError && sendError.chatId !== chatId) clearError();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [chatId]);

  const messages = chat.data?.messages ?? [];
  const streaming = !!pending && (pending.status === 'waiting' || pending.status === 'streaming');

  // Автопрокрутка к последнему сообщению, если пользователь у нижнего края.
  const stickRef = useRef(true);
  useLayoutEffect(() => {
    const el = scrollRef.current;
    if (el && stickRef.current) el.scrollTop = el.scrollHeight;
  }, [messages.length, pending?.assistantText, pending?.status, chatId]);

  const onScroll = () => {
    const el = scrollRef.current;
    if (el) stickRef.current = el.scrollHeight - el.scrollTop - el.clientHeight < 80;
  };

  const handleSubmit = async (text = draft) => {
    const content = text.trim();
    if (!content || !workspaceId || !modelCode || streaming || creating) return;
    setDraft('');
    setCreateError(null);
    stickRef.current = true;
    let targetId = chatId;

    if (!targetId) {
      setCreating(true);
      try {
        const created = await api.createChat(workspaceId, {
          model_code: modelCode,
          title: content.length > 60 ? `${content.slice(0, 57).trimEnd()}…` : content,
        });
        // Кладём пустой диалог в кеш, чтобы не делать лишний запрос при переходе.
        queryClient.setQueryData<ChatDetail>(queryKeys.chat(workspaceId, created.id), { ...created, messages: [] });
        void queryClient.invalidateQueries({ queryKey: queryKeys.chats(workspaceId), exact: true });
        targetId = created.id;
        navigate(`/chat/${created.id}`);
      } catch (e) {
        setDraft(content);
        setCreating(false);
        setCreateError({ error: e, content });
        return;
      }
      setCreating(false);
    }

    const result = await send(targetId, content, modelCode);
    if (result === 'preflight_error') setDraft((d) => d || content);
  };

  const onModelChange = (code: string) => {
    setModelCode(code);
    localStorage.setItem(MODEL_KEY, code);
  };

  const newChat = () => {
    stop();
    clearError();
    navigate('/chat');
    setTimeout(() => composerRef.current?.focus(), 0);
  };

  const activeModel = textModels.find((m) => m.code === modelCode);
  const otherWorkspace = workspaces.find((w) => w.id !== workspaceId);
  const isEmptyConversation = !messages.length && !pending;

  let body: React.ReactNode;
  if (chatId && chat.isPending) {
    body = <MessageListSkeleton />;
  } else if (chatId && chat.isError) {
    const notFound = isApiError(chat.error) && (chat.error.code === 'NOT_FOUND' || chat.error.code === 'FORBIDDEN_WORKSPACE');
    body = (
      <ErrorState
        className="h-full justify-center"
        error={chat.error}
        actions={
          <>
            {!notFound && (
              <Button onClick={() => chat.refetch()}>
                <RotateCw className="size-3.5" strokeWidth={1.75} />
                Повторить
              </Button>
            )}
            <Button variant="ghost" onClick={newChat}>
              Новый диалог
            </Button>
          </>
        }
      />
    );
  } else if (isEmptyConversation) {
    body = (
      <div className="flex h-full flex-col items-center justify-center px-6" data-testid="chat-empty">
        <EmptyState
          icon={MessageSquarePlus}
          title={chatId ? 'В диалоге пока нет сообщений' : 'Новый диалог'}
          description="Опишите задачу своими словами. Ответ появится по мере генерации, диалог сохранится в истории текущего пространства."
        />
        <div className="-mt-4 w-full max-w-lg space-y-1.5">
          <p className="px-1 text-xs text-fg-subtle">Например:</p>
          {EXAMPLES.map((ex) => (
            <button
              key={ex}
              type="button"
              onClick={() => {
                setDraft(ex);
                composerRef.current?.focus();
              }}
              className="block w-full rounded-md border border-line px-3 py-2 text-left text-sm text-fg-muted transition-colors hover:border-line-strong hover:bg-surface hover:text-fg"
            >
              {ex}
            </button>
          ))}
        </div>
      </div>
    );
  } else {
    body = <MessageList messages={messages} pending={pending} models={textModels} />;
  }

  const activeError = sendError ?? createError;
  const errorInfo = activeError ? describeError(activeError.error) : null;
  const dismissError = () => {
    clearError();
    setCreateError(null);
  };

  return (
    <div className="flex h-full">
      <ChatHistory
        chats={chats.data?.items}
        isPending={chats.isPending}
        error={chats.isError ? chats.error : null}
        onRetry={() => chats.refetch()}
        onNew={newChat}
      />

      <section className="flex min-w-0 flex-1 flex-col" aria-label="Диалог">
        <div className="flex h-12 shrink-0 items-center gap-3 border-b border-line px-5">
          <p className="min-w-0 truncate text-sm text-fg-muted" data-testid="chat-title">
            {chatId ? (chat.data?.title ?? ' ') : 'Новый диалог'}
          </p>
          <div className="ml-auto">
            <ModelSelect
              models={textModels}
              value={modelCode}
              onChange={onModelChange}
              loading={models.isPending}
              disabled={streaming}
            />
          </div>
        </div>

        <div ref={scrollRef} onScroll={onScroll} className="min-h-0 flex-1 overflow-y-auto">
          {body}
        </div>

        <div className="mx-auto w-full max-w-190 shrink-0 px-6 pb-5">
          {activeError && errorInfo && (
            <ErrorState
              variant="inline"
              className="mb-2"
              error={activeError.error}
              actions={
                <>
                  {errorInfo.retryable && (
                    <Button
                      size="sm"
                      onClick={() => {
                        dismissError();
                        void handleSubmit(activeError.content);
                      }}
                    >
                      <RotateCw className="size-3.5" strokeWidth={1.75} />
                      Повторить
                    </Button>
                  )}
                  {errorInfo.kind === 'limit' && otherWorkspace && (
                    <Button
                      size="sm"
                      onClick={() => {
                        dismissError();
                        setCurrentId(otherWorkspace.id);
                        navigate('/chat');
                      }}
                    >
                      <ArrowLeftRight className="size-3.5" strokeWidth={1.75} />
                      Перейти в «{otherWorkspace.name}»
                    </Button>
                  )}
                  <Button size="sm" variant="ghost" onClick={dismissError}>
                    <X className="size-3.5" strokeWidth={1.75} />
                    Скрыть
                  </Button>
                </>
              }
            />
          )}
          <Composer
            ref={composerRef}
            value={draft}
            onChange={setDraft}
            onSubmit={() => void handleSubmit()}
            onStop={stop}
            streaming={streaming || creating}
            disabled={!workspaceId || (!!chatId && chat.isError)}
            modelName={activeModel?.display_name}
          />
        </div>
      </section>
    </div>
  );
}
