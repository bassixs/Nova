import { forwardRef, useEffect, useImperativeHandle, useRef, type KeyboardEvent } from 'react';
import { ArrowUp, Square } from 'lucide-react';
import { Button } from '@/components/ui/Button';
import { Tooltip } from '@/components/ui/Tooltip';
import { PdnBanner } from '@/components/PdnBanner';

const MAX_LENGTH = 8000;

export interface ComposerHandle {
  focus: () => void;
}

export const Composer = forwardRef<
  ComposerHandle,
  {
    value: string;
    onChange: (v: string) => void;
    onSubmit: () => void;
    onStop: () => void;
    streaming: boolean;
    disabled?: boolean;
    modelName?: string;
  }
>(function Composer({ value, onChange, onSubmit, onStop, streaming, disabled, modelName }, ref) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  useImperativeHandle(ref, () => ({ focus: () => textareaRef.current?.focus() }), []);

  // Авто-высота поля ввода (до ~8 строк).
  useEffect(() => {
    const el = textareaRef.current;
    if (!el) return;
    el.style.height = 'auto';
    el.style.height = `${Math.min(el.scrollHeight, 200)}px`;
  }, [value]);

  const canSend = !streaming && !disabled && value.trim().length > 0;

  const onKeyDown = (e: KeyboardEvent<HTMLTextAreaElement>) => {
    if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
      e.preventDefault();
      if (canSend) onSubmit();
    }
  };

  return (
    <div className="space-y-2">
      <PdnBanner />
      <div className="rounded-xl border border-line-strong bg-surface transition-colors focus-within:border-accent">
        <label htmlFor="chat-input" className="sr-only">
          Сообщение
        </label>
        <textarea
          id="chat-input"
          data-testid="chat-input"
          ref={textareaRef}
          rows={1}
          value={value}
          maxLength={MAX_LENGTH}
          onChange={(e) => onChange(e.target.value)}
          onKeyDown={onKeyDown}
          disabled={disabled}
          placeholder="Напишите задачу или вопрос…"
          className="block max-h-50 w-full resize-none bg-transparent px-4 pt-3 pb-1 text-base text-fg outline-none placeholder:text-fg-subtle disabled:cursor-not-allowed"
        />
        <div className="flex items-center gap-3 px-3 pb-2.5">
          <p className="truncate text-xs text-fg-subtle">
            {modelName ? (
              <>
                Ответит <span className="text-fg-muted">{modelName}</span>
              </>
            ) : (
              'Модель не выбрана'
            )}
            <span className="mx-1.5 text-fg-disabled">·</span>
            Enter — отправить, Shift+Enter — новая строка
          </p>
          <div className="ml-auto flex items-center gap-2">
            {value.length > MAX_LENGTH * 0.8 && (
              <span className="text-xs text-fg-subtle tabular-nums">
                {value.length} / {MAX_LENGTH}
              </span>
            )}
            {streaming ? (
              <Tooltip content="Остановить генерацию">
                <Button variant="secondary" size="icon-sm" onClick={onStop} aria-label="Остановить генерацию" data-testid="stop">
                  <Square className="size-3 fill-current" strokeWidth={2} />
                </Button>
              </Tooltip>
            ) : (
              <Button
                variant="primary"
                size="icon-sm"
                onClick={onSubmit}
                disabled={!canSend}
                aria-label="Отправить"
                data-testid="send"
              >
                <ArrowUp className="size-4" strokeWidth={2} />
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
});
