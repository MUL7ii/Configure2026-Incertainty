// @vitest-environment jsdom
import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen } from '@testing-library/react';
import { createMockEngine } from '@/lib/mock/engine';
import { iso, makeOrder, makeRider, makeSnapshot, makeSuggestion } from '@/lib/fixtures';
import Kpis from './Kpis';
import RiderLanes from './RiderLanes';
import Suggestions from './Suggestions';
import { AlertsList, AtRiskList } from './RailLists';

afterEach(cleanup);

describe('Kpis', () => {
  it('shows the four tiles with large values', () => {
    render(<Kpis snapshot={createMockEngine().snapshot()} />);
    for (const name of ['On-time', 'At-risk orders', 'Riders', 'Overloaded']) {
      expect(screen.getByRole('region', { name })).toBeTruthy();
    }
    expect(screen.getByText('92.5%')).toBeTruthy();
    expect(screen.getByText('Naive dispatch 84% vs auto 95%')).toBeTruthy();
  });

  it('shows a placeholder while loading', () => {
    render(<Kpis snapshot={null} />);
    expect(document.querySelectorAll('.kpi--skeleton')).toHaveLength(4);
  });
});

describe('Suggestions', () => {
  const many = ['a', 'b', 'c', 'd', 'e'].map((id, i) => makeSuggestion({ suggestion_id: id, saves_s: 600 - i * 60 }));

  it('shows three and expands the rest', () => {
    render(<Suggestions snapshot={makeSnapshot({ suggestions: many })} onAccept={vi.fn()} onDismiss={vi.fn()} onWhy={vi.fn()} />);
    expect(screen.getAllByRole('button', { name: 'Accept' })).toHaveLength(3);
    fireEvent.click(screen.getByRole('button', { name: '+2 more' }));
    expect(screen.getAllByRole('button', { name: 'Accept' })).toHaveLength(5);
  });

  it('accepts, dismisses and explains', () => {
    const onAccept = vi.fn();
    const onDismiss = vi.fn();
    const onWhy = vi.fn();
    render(<Suggestions snapshot={makeSnapshot({ suggestions: [makeSuggestion()] })} onAccept={onAccept} onDismiss={onDismiss} onWhy={onWhy} />);
    fireEvent.click(screen.getByRole('button', { name: 'Accept' }));
    fireEvent.click(screen.getByRole('button', { name: 'Dismiss' }));
    fireEvent.click(screen.getByRole('button', { name: 'Why?' }));
    expect(onAccept).toHaveBeenCalledWith('S1');
    expect(onDismiss).toHaveBeenCalledWith('S1');
    expect(onWhy).toHaveBeenCalledWith({ kind: 'suggestion', id: 'S1' });
  });

  it('is calm when there is nothing to suggest', () => {
    render(<Suggestions snapshot={makeSnapshot({ suggestions: [], orders: [] })} onAccept={vi.fn()} onDismiss={vi.fn()} onWhy={vi.fn()} />);
    expect(screen.getByText(/Every promise looks safe/)).toBeTruthy();
  });
});

describe('RiderLanes', () => {
  const snap = makeSnapshot({
    riders: [
      makeRider({ rider_id: 'R1' }),
      makeRider({ rider_id: 'R2', stuck: true }),
      makeRider({ rider_id: 'R3', overloaded: true, load_kg: 14 }),
    ],
    orders: [
      makeOrder({ order_id: 'O1', rider_id: 'R1', slack_s: 600, eta_ts: iso(600) }),
      makeOrder({ order_id: 'O2', rider_id: 'R2', slack_s: -120, eta_ts: iso(900), promise_ts: iso(780) }),
    ],
  });

  it('renders one lane per rider with tags', () => {
    render(<RiderLanes snapshot={snap} onWhy={vi.fn()} />);
    expect(screen.getAllByRole('listitem')).toHaveLength(3);
    expect(screen.getByText('Stuck')).toBeTruthy();
    expect(screen.getByText('Overloaded')).toBeTruthy();
    expect(screen.getByText('Now')).toBeTruthy();
  });

  it('opens the why panel from an order bar', () => {
    const onWhy = vi.fn();
    render(<RiderLanes snapshot={snap} onWhy={onWhy} />);
    fireEvent.click(screen.getByRole('button', { name: /Order O2 to Kodambakkam/ }));
    expect(onWhy).toHaveBeenCalledWith({ kind: 'order', id: 'O2' });
  });
});

describe('rail lists', () => {
  it('lists at-risk orders with their top cause', () => {
    const snap = makeSnapshot({
      orders: [makeOrder({ order_id: 'O9', slack_s: -300, causes: [{ cause: 'traffic', seconds: 240 }] })],
    });
    render(<AtRiskList snapshot={snap} onWhy={vi.fn()} />);
    expect(screen.getByText('Traffic on route, +4 min')).toBeTruthy();
  });

  it('shows plain empty copy', () => {
    render(<AlertsList snapshot={makeSnapshot()} />);
    expect(screen.getByText('No alerts')).toBeTruthy();
  });
});
