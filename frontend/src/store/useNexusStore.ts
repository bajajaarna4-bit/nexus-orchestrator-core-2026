import { create } from 'zustand';
import { OrchestratorEvent, UserInfo } from '@/types/nexus';

export type NavTab =
  | 'mission'
  | 'workflows'
  | 'tools'
  | 'routing'
  | 'governance'
  | 'audit';

interface NexusState {
  // Security: strictly in-memory tokens (never localStorage)
  accessToken: string | null;
  refreshToken: string | null;
  user: UserInfo | null;
  activeTab: NavTab;
  selectedRunId: string | null;
  commandPaletteOpen: boolean;
  liveEvents: OrchestratorEvent[];
  wsConnected: boolean;

  setAuth: (accessToken: string, refreshToken: string, user: UserInfo) => void;
  logout: () => void;
  setActiveTab: (tab: NavTab) => void;
  setSelectedRunId: (runId: string | null) => void;
  setCommandPaletteOpen: (open: boolean) => void;
  pushLiveEvent: (event: OrchestratorEvent) => void;
  setWsConnected: (connected: boolean) => void;
}

export const useNexusStore = create<NexusState>((set) => ({
  accessToken: null,
  refreshToken: null,
  user: null,
  activeTab: 'mission',
  selectedRunId: null,
  commandPaletteOpen: false,
  liveEvents: [],
  wsConnected: false,

  setAuth: (accessToken, refreshToken, user) =>
    set({ accessToken, refreshToken, user }),
  logout: () =>
    set({ accessToken: null, refreshToken: null, user: null, liveEvents: [] }),
  setActiveTab: (activeTab) => set({ activeTab }),
  setSelectedRunId: (selectedRunId) => set({ selectedRunId }),
  setCommandPaletteOpen: (commandPaletteOpen) => set({ commandPaletteOpen }),
  pushLiveEvent: (event) =>
    set((state) => ({
      liveEvents: [event, ...state.liveEvents].slice(0, 60),
    })),
  setWsConnected: (wsConnected) => set({ wsConnected }),
}));
