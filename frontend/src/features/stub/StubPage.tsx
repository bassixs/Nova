import { Link, useLocation } from 'react-router';
import { ArrowLeft, Layers } from 'lucide-react';
import { sectionTitle } from '@/app/navigation';
import { Button } from '@/components/ui/Button';
import { EmptyState } from '@/components/states/EmptyState';

/** Чистая заглушка для будущих разделов Альфы 0.1 (вне скоупа TASK-001). */
export function StubPage() {
  const { pathname } = useLocation();
  const title = sectionTitle(pathname);

  return (
    <div className="flex h-full items-center justify-center p-6">
      <EmptyState
        icon={Layers}
        title={title}
        description="Раздел запланирован в следующих задачах Спринта 1–2 Альфы 0.1. Сейчас доступен свободный чат."
        action={
          <Link to="/chat">
            <Button variant="secondary">
              <ArrowLeft className="size-4" strokeWidth={1.75} />
              Вернуться в свободный чат
            </Button>
          </Link>
        }
      />
    </div>
  );
}
