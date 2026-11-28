'use client';

import { Tab, TabList, TabPanel, TabPanels, Tabs } from '@carbon/react';
import type { Snapshot } from '@/lib/contract';
import { atRiskOrders } from '@/lib/selectors';
import { AlertsList, AtRiskList } from './RailLists';
import Suggestions from './Suggestions';
import type { WhyTarget } from './WhyPanel';

interface Props {
  snapshot: Snapshot;
  onAccept: (id: string) => void;
  onDismiss: (id: string) => void;
  onWhy: (target: WhyTarget) => void;
}

export default function Rail({ snapshot, onAccept, onDismiss, onWhy }: Props) {
  const atRisk = atRiskOrders(snapshot).length;
  const alerts = snapshot.alerts.length;

  return (
    <aside className="rail" aria-label="Suggestions and alerts">
      <Suggestions suggestions={snapshot.suggestions} onAccept={onAccept} onDismiss={onDismiss} onWhy={onWhy} />
      <section className="rail__tabs">
        <Tabs>
          <TabList aria-label="At-risk orders and alerts" contained fullWidth>
            <Tab>{`At-risk (${atRisk})`}</Tab>
            <Tab>{`Alerts (${alerts})`}</Tab>
          </TabList>
          <TabPanels>
            <TabPanel>
              <AtRiskList snapshot={snapshot} onWhy={onWhy} />
            </TabPanel>
            <TabPanel>
              <AlertsList snapshot={snapshot} />
            </TabPanel>
          </TabPanels>
        </Tabs>
      </section>
    </aside>
  );
}
