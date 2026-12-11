import { useEffect, useState } from 'react';
import { bookEventTickets } from '../services/api.js';
import { calculateTotalPrice, formatDateTime, formatMoney } from '../utils/format.js';
import Alert from './Alert.jsx';

export default function BookingModal({ event, onClose, onBooked }) {
  const [quantity, setQuantity] = useState('1');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setQuantity('1');
    setError('');
  }, [event]);

  if (!event) return null;

  const parsedQty = Number(quantity);
  const isValidInt = Number.isInteger(parsedQty) && parsedQty > 0;
  const estimatedTotal = isValidInt
    ? calculateTotalPrice(event.ticket_price, parsedQty)
    : '0.00';

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');

    if (!isValidInt) {
      setError('Please enter a valid positive whole number of tickets.');
      return;
    }
    if (parsedQty > event.available_seats) {
      setError(`Ticket quantity cannot exceed ${event.available_seats} available seats.`);
      return;
    }

    setSubmitting(true);
    try {
      const booking = await bookEventTickets(event.id, parsedQty);
      onBooked(booking);
    } catch (err) {
      setError(err.message || 'Booking failed. Please try again.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="booking-modal-title"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 px-4"
    >
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl">
        <div className="flex items-start justify-between gap-4">
          <div>
            <h2 id="booking-modal-title" className="text-lg font-bold text-slate-900">
              Book Tickets
            </h2>
            <p className="mt-0.5 text-sm text-slate-600">{event.name}</p>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="rounded-md px-2 py-1 text-sm text-slate-500 hover:bg-slate-100"
          >
            Close
          </button>
        </div>

        <div className="mt-4 rounded-xl bg-slate-50 p-4 text-sm text-slate-600 space-y-1">
          <p>
            <span className="font-medium text-slate-700">Venue:</span> {event.venue}
          </p>
          <p>
            <span className="font-medium text-slate-700">Date:</span>{' '}
            {formatDateTime(event.date_time)}
          </p>
          <p>
            <span className="font-medium text-slate-700">Unit Price:</span>{' '}
            {formatMoney(event.ticket_price)}
          </p>
          <p>
            <span className="font-medium text-slate-700">Available Seats:</span>{' '}
            {event.available_seats}
          </p>
        </div>

        <form onSubmit={handleSubmit} noValidate className="mt-4 space-y-4">
          <Alert type="error" message={error} />

          <div>
            <label htmlFor="booking-quantity" className="block text-sm font-medium text-slate-700 mb-1">
              Number of Tickets
            </label>
            <input
              id="booking-quantity"
              type="number"
              min="1"
              max={event.available_seats}
              step="1"
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="w-full rounded-lg border border-slate-300 px-3.5 py-2.5 text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500"
            />
          </div>

          <div className="flex items-center justify-between rounded-xl border border-indigo-100 bg-indigo-50 px-4 py-3">
            <span className="text-sm font-medium text-indigo-900">Estimated Total</span>
            <span className="text-lg font-bold text-indigo-700">${estimatedTotal}</span>
          </div>

          <div className="flex justify-end gap-3">
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-medium text-slate-700 hover:bg-slate-50"
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={submitting}
              className="rounded-lg bg-indigo-600 px-4 py-2 text-sm font-semibold text-white hover:bg-indigo-700 disabled:opacity-60"
            >
              {submitting ? 'Booking...' : 'Confirm Booking'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
