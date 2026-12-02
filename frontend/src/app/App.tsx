import { BrowserRouter, Navigate, Route, Routes } from 'react-router';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { TooltipProvider } from '@/components/ui/Tooltip';
import { WorkspaceProvider } from '@/state/workspace';
import { AppShell } from '@/components/layout/AppShell';
import { ChatPage } from '@/features/chat/ChatPage';
import { StubPage } from '@/features/stub/StubPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: false,
      refetchOnWindowFocus: false,
    },
  },
});

export function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <TooltipProvider delayDuration={300}>
        <BrowserRouter>
          <WorkspaceProvider>
            <Routes>
              <Route element={<AppShell />}>
                <Route index element={<Navigate to="/chat" replace />} />
                <Route path="/chat" element={<ChatPage />} />
                <Route path="/chat/:chatId" element={<ChatPage />} />
                <Route path="/scenarios/:scenarioCode" element={<StubPage />} />
                <Route path="/images" element={<StubPage />} />
                <Route path="/academy" element={<StubPage />} />
                <Route path="/workspace/members" element={<StubPage />} />
                <Route path="/workspace/usage" element={<StubPage />} />
                <Route path="*" element={<Navigate to="/chat" replace />} />
              </Route>
            </Routes>
          </WorkspaceProvider>
        </BrowserRouter>
      </TooltipProvider>
    </QueryClientProvider>
  );
}
