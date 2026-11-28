'use client';

import { useCallback, useRef, useState, useSyncExternalStore } from 'react';
import { InlineNotification, SkeletonText, Tab, TabList, TabPanel, TabPanels, Tabs, ToastNotification } from '@carbon/react';
import type { Command } from '@/lib/contract';
import { formatClock } from '@/lib/format';
import { nudgeSplit, ratioFromPointer } from '@/lib/split';
import { useDispatch } from '@/lib/use-dispatch';
import Header from './Header';
import Kpis from './Kpis';
import MapPanel from './MapPanel';
import Rail from './Rail';
import RiderLanes from './RiderLanes';
import ScenarioBar from './ScenarioBar';
import WhyPanel, { type WhyTarget } from './WhyPanel';

const WIDE_QUERY = '(min-width: 1600px)';

function useWide(): boolean {
  return useSyncExternalStore(
    (notify) => {
      const mq = window.matchMedia(WIDE_QUERY);
      mq.addEventListener('change', notify);
      return () => mq.removeEventListener('change', notify);
    },
    () => window.matchMedia(WIDE_QUERY).matches,
    () => false,
  );
}

function Splitter({ ratio, onChange, containerRef }: { ratio: number; onChange: (r: number) => void; containerRef: React.RefObject<HTMLDivElement | null> }) {
  const onPointerDown = (e: React.PointerEvent<HTMLDivElement>) => {
    e.preventDefault();
    const box = containerRef.current?.getBoundingClientRect();
    if (!box) return;
    const target = e.currentTarget;
    target.setPointerCapture(e.pointerId);
    const move = (ev: PointerEvent) => onChange(ratioFromPointer(ev.clientX, box.left, box.width));
    const up = () => {
      target.removeEventListener('pointermove', move);
      target.removeEventListener('pointerup', up);
    };
    target.addEventListener('pointermove', move);
    target.addEventListener('pointerup', up);
  };
  return (
    <div
      className="splitter"
      role="separator"
      aria-orientation="vertical"
      aria-label="Resize lanes and map"
      aria-valuemin={35}
      aria-valuemax={75}
      aria-valuenow={Math.round(ratio * 100)}
      tabIndex={0}
      onPointerDown={onPointerDown}
      onKeyDown={(e) => {
        if (e.key === 'ArrowLeft') onChange(nudgeSplit(ratio, -1));
        if (e.key === 'ArrowRight') onChange(nudgeSplit(ratio, 1));
      }}
    >
      <span className="splitter__grip" aria-hidden="true" />
    </div>
  );
}

function Loading({ status }: { status: string }) {
  const failing = status === 'reconnecting';
  return (
    <div className="empty empty--page" role="status">
      <p className="empty__title">{failing ? 'Cannot reach the dispatch service' : 'Connecting to dispatch'}</p>
      <p className="empty__body">
        {failing ? 'Retrying automatically. Nothing is lost, the board will refill when the connection is back.' : 'Loading riders and orders from the hub.'}
      </p>
      <SkeletonText paragraph lineCount={3} width="320px" />
    </div>
  );
}

export default function Dashboard() {
  const { snapshot, status, send } = useDispatch();
  const wide = useWide();
  const [stageTab, setStageTab] = useState(0);
  const [split, setSplit] = useState(0.58);
  const [why, setWhy] = useState<WhyTarget | null>(null);
  const [selectedRider, setSelectedRider] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const stageRef = useRef<HTMLDivElement>(null);

  const command = useCallback(
    (cmd: Command) => {
      send(cmd).catch(() => setNotice('That change was not sent. Check the connection and try again.'));
    },
    [send],
  );

  const accept = useCallback((id: string) => command({ type: 'command.accept_suggestion', data: { suggestion_id: id } }), [command]);
  const dismiss = useCallback((id: string) => command({ type: 'command.dismiss_suggestion', data: { suggestion_id: id } }), [command]);

  const connected = status === 'live' || status === 'demo';

  return (
    <div className="shell">
      <Header snapshot={snapshot} status={status} onCommand={command} />

      <main className="shell__main">
        {snapshot && !connected && (
          <InlineNotification
            kind="warning"
            lowContrast
            hideCloseButton
            title="Connection lost."
            subtitle={`Showing the last update from ${formatClock(snapshot.sim_ts, false)}. Retrying automatically.`}
          />
        )}

        <Kpis snapshot={snapshot} />

        {!snapshot ? (
          <Loading status={status} />
        ) : (
          <div className="workspace">
            <section className="stage" aria-label="Riders and map">
              {wide ? (
                <div className="stage__split" ref={stageRef} style={{ gridTemplateColumns: `${split}fr 12px ${1 - split}fr` }}>
                  <div className="stage__pane">
                    <h2 className="stage__title">Rider lanes</h2>
                    <RiderLanes snapshot={snapshot} onWhy={setWhy} />
                  </div>
                  <Splitter ratio={split} onChange={setSplit} containerRef={stageRef} />
                  <div className="stage__pane">
                    <h2 className="stage__title">Map</h2>
                    <MapPanel snapshot={snapshot} selectedRiderId={selectedRider} onSelectRider={setSelectedRider} onWhy={setWhy} />
                  </div>
                </div>
              ) : (
                <Tabs selectedIndex={stageTab} onChange={({ selectedIndex }) => setStageTab(selectedIndex)}>
                  <TabList aria-label="Main view">
                    <Tab>Rider lanes</Tab>
                    <Tab>Map</Tab>
                  </TabList>
                  <TabPanels>
                    <TabPanel>
                      <RiderLanes snapshot={snapshot} onWhy={setWhy} />
                    </TabPanel>
                    <TabPanel>{stageTab === 1 && <MapPanel snapshot={snapshot} selectedRiderId={selectedRider} onSelectRider={setSelectedRider} onWhy={setWhy} />}</TabPanel>
                  </TabPanels>
                </Tabs>
              )}
            </section>

            <Rail snapshot={snapshot} onAccept={accept} onDismiss={dismiss} onWhy={setWhy} />
          </div>
        )}
      </main>

      <ScenarioBar snapshot={snapshot} onCommand={command} />

      <footer className="attribution">
        <span>
          Map data © <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap contributors</a>, available under the Open Database Licence (ODbL).
        </span>
      </footer>

      <WhyPanel target={why} snapshot={snapshot} onClose={() => setWhy(null)} onWhy={setWhy} onAccept={accept} onDismiss={dismiss} />

      {notice && (
        <div className="toast">
          <ToastNotification kind="error" title="Not sent" subtitle={notice} timeout={6000} onClose={() => setNotice(null)} onCloseButtonClick={() => setNotice(null)} />
        </div>
      )}
    </div>
  );
}
