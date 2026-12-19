export const UPGRADES = [
  ['scanner', 'Rapid scanner', 'Speeds up barcode reading', 3, 180, 'Scan delay drops from 450 ms to 300 / 150 / 0 ms'],
  ['autoScan', 'Hands-free scanner', 'Reads labels on arrival', 1, 720, 'Automatically scan new parcels'],
  ['speed', 'Belt speed controller', 'Gives operators time to sort', 3, 250, '+2 s of parcel clearance time per tier'],
  ['belts', 'Additional conveyor', 'Separates your incoming parcels', 1, 950, '+1 active intake belt, up to three'],
  ['storage', 'Freight storage', 'Makes room for larger consignments', 3, 320, '+1 queue slot per tier; unlock oversized cargo'],
  ['autoSort', 'Automatic sorter', 'Routes one ready parcel at intervals', 3, 1550, 'Sort one ready parcel every 5 / 4 / 3 arrivals'],
  ['inspection', 'Inspection kit', 'Helps identify problematic labels', 1, 620, 'Automatically inspects unreadable labels'],
  ['lives', 'Error allowance', 'Adds a buffer for sorting mistakes', 3, 290, '+1 life per tier in standard timed shifts'],
  ['time', 'Shift extension', 'Improves career quota windows', 3, 340, '+5 seconds per tier in career mode'],
  ['docks', 'Extra dock doors', 'Dispatch more loaded orders side by side', 3, 680, '+1 simultaneous loaded order per tier'],
  ['trucks', 'Larger trucks', 'Carry more orders in one dispatch', 3, 840, '+2 concurrent out-for-delivery orders per tier'],
  ['training', 'Training equipment', 'Improves staff training efficiency', 2, 510, '+1 training point per action per tier'],
].map(([id,name,description,max,base,benefit]) => ({id,name,description,max,base,benefit}));

export const WAREHOUSES = [
  ['Small Garage Warehouse', 0, 1, 10], ['Local Sorting Center', 1800, 2, 33], ['Regional Distribution Center', 4800, 3, 56],
  ['National Logistics Hub', 9800, 4, 79], ['Mega Automated Warehouse', 19600, 5, 102],
].map(([name,price,capacity,cost], tier) => ({ name, price, capacity, cost, tier }));

export const ROLES = [
  ['Scanner', 19, 'Scans newly arrived parcels automatically.'], ['Sorter', 26, 'Routes parcels with completed handling.'],
  ['Inspector', 23, 'Handles irregular parcels after scanning.'], ['Assistant', 16, 'Extends selected parcels’ belt deadlines.'],
  ['Technician', 24, 'Reduces shift maintenance and belt wear.'], ['Driver', 22, 'Delivers correctly sorted parcels on shift close.'],
  ['Supervisor', 27, 'Earns additional revenue while a combo is active.'],
].map(([name,salary,description]) => ({ name, salary, description }));

export const GOALS = [
  ['daily-sort', 'Daily dispatch', 'Sort 100 packages today.', 'day', 'sorted', 100, 350],
  ['daily-express', 'Priority service', 'Sort 20 express deliveries today.', 'day', 'express', 20, 300],
  ['daily-accuracy', 'Quality service', 'Finish a shift with at least 95% accuracy today.', 'day', 'accuracy', 95, 125],
  ['weekly-fragile', 'Handle with care', 'Process 50 fragile parcels this week.', 'week', 'fragile', 50, 550],
  ['weekly-profit', 'In the black', 'Earn ₱5,000 of net shift profit this week.', 'week', 'profit', 5000, 650],
  ['weekly-combo', 'Unbroken chain', 'Reach a 30-parcel combo this week.', 'week', 'combo', 30, 750],
  ['first', 'First Delivery', 'Sort your first package in a settled shift.', 'all', 'sorted', 1, 120],
  ['rookie', 'Sorting Rookie', 'Sort 50 parcels.', 'all', 'sorted', 50, 220],
  ['barcode', 'Barcode Master', 'Scan 100 barcodes.', 'all', 'scans', 100, 320],
  ['speed', 'Speed Demon', 'Reach a ten-parcel combo.', 'all', 'combo', 10, 240],
  ['perfect', 'Perfect Shift', 'Finish a perfect shift.', 'all', 'perfect', 1, 250],
  ['expert', 'Warehouse Expert', 'Reach warehouse tier 3.', 'all', 'warehouse', 3, 640],
  ['manager', 'Logistics Manager', 'Complete career level 25.', 'all', 'level', 25, 700],
  ['millionaire', 'Millionaire Entrepreneur', 'Earn ₱1,000,000 in net shift profit.', 'all', 'profit', 1000000, 3000],
  ['legend', 'Sorting Legend', 'Complete all 50 career levels.', 'all', 'level', 50, 2400],
].map(([id,name,description,period,metric,target,reward]) => ({id,name,description,period,metric,target,reward}));

export function periodStart(period, now) {
  const date = new Date(now);
  if (period === 'all') return 0;
  date.setUTCHours(0, 0, 0, 0);
  if (period === 'week') date.setUTCDate(date.getUTCDate() - (date.getUTCDay() + 6) % 7);
  if (period === 'month') date.setUTCDate(1);
  return date.getTime();
}
