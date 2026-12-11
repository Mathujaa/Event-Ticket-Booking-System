import { formatDateTime, formatMoney } from '../utils/format.js';

export default function EventCard({ event, onBook }) {
  const isSoldOut = event.available_seats <= 0;
  const hasStarted = new Date(event.date_time).getTime() <= Date.now();
  const isDisabled = isSoldOut || hasStarted;

  let buttonLabel = 'Book Tickets';
  if (hasStarted) {
    buttonLabel = 'Event Started';
  } else if (isSoldOut) {
    buttonLabel = 'Sold Out';
  }

  return (
    <article className="flex flex-col justify-between rounded-2xl border border-slate-200 bg-white p-6 shadow-sm transition-shadow hover:shadow-md">
      <div>
        <div className="flex items-center justify-between gap-2">
          <span className="inline-flex items-center rounded-full bg-indigo-50 px-2.5 py-1 text-xs font-semibold text-indigo-700">
            {event.category}
          </span>
          <span className="text-xs font-mono text-slate-500">{event.event_code}</span>
        </div>

        <h2 className="mt-3 text-lg font-bold text-slate-900">{event.name}</h2>

        <dl className="mt-4 space-y-2 text-sm text-slate-600">
          <div className="flex justify-between gap-2">
            <dt className="font-medium text-slate-500">Venue</dt>
            <dd className="text-right text-slate-800">{event.venue}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="font-medium text-slate-500">Date &amp; Time</dt>
            <dd className="text-right text-slate-800">{formatDateTime(event.date_time)}</dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="font-medium text-slate-500">Price</dt>
            <dd className="text-right font-semibold text-slate-900">
              {formatMoney(event.ticket_price)}
            </dd>
          </div>
          <div className="flex justify-between gap-2">
            <dt className="font-medium text-slate-500">Availability</dt>
            <dd className="text-right">
              {isSoldOut ? (
                <span className="font-semibold text-red-600">Sold out</span>
              ) : (
                <span className="font-medium text-emerald-700">
                  {event.available_seats} seats left
                </span>
              )}
            </dd>
          </div>
        </dl>
      </div>

      <button
        type="button"
        disabled={isDisabled}
        onClick={() => onBook(event)}
        className="mt-6 w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white hover:bg-indigo-700 focus:outline-none focus:ring-2 focus:ring-indigo-500 disabled:cursor-not-allowed disabled:bg-slate-200 disabled:text-slate-500"
      >
        {buttonLabel}
      </button>
    </article>
  );
}
