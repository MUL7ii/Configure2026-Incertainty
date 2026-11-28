import { Bicycle, DeliveryTruck, Flash } from '@carbon/icons-react';
import type { VehicleKind } from '@/lib/contract';
import { vehicleLabel } from '@/lib/format';

export default function VehicleIcon({ vehicle, size = 20 }: { vehicle: VehicleKind; size?: number }) {
  const label = vehicleLabel(vehicle);
  if (vehicle === 'cargo_3w') return <DeliveryTruck size={size} aria-label={label} />;
  if (vehicle === 'ev_scooter') return <Flash size={size} aria-label={label} />;
  return <Bicycle size={size} aria-label={label} />;
}
