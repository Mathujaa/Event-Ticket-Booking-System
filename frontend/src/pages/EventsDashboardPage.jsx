import { useCallback, useEffect, useState } from 'react';
import Alert from '../components/Alert.jsx';
import BookingModal from '../components/BookingModal.jsx';
import EventCard from '../components/EventCard.jsx';
import EventSearchBar from '../components/EventSearchBar.jsx';
import { fetchUpcomingEvents, searchEvents } from '../services/api.js';

export default function EventsDashboardPage() {
  const [events, setEvents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [successMessage, setSuccessMessage] = useState('');
  const [selectedEvent, setSelectedEvent] = useState(null);

  const loadUpcoming = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const data = await fetchUpcomingEvents();
      setEvents(data);
    } catch (err) {
      setError(err.message || 'Failed to load upcoming events.');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadUpcoming();
  }, [loadUpcoming]);

  const handleSearch = async (filters) => {
    setLoading(true);
    setError('');
    setSuccessMessage('');
    try {
      const data = await searchEvents(filters);
      setEvents(data);
    } catch (err) {
      setError(err.message || 'Failed to search events.');
    } finally {
      setLoading(false);
    }
  };

  const handleBooked = async (booking) => {
    setSelectedEvent(null);
    setSuccessMessage(
      `Booking #${booking.id} confirmed for ${booking.tickets} ticket(s).`
    );
    await loadUpcoming();
  };

  return (
    <div className="space-y-6">
      <section className="rounded-2xl bg-indigo-700 px-6 py-8 text-white shadow-sm">
        <h1 className="text-2xl font-bold sm:text-3xl">Upcoming Events</h1>
        <p className="mt-2 max-w-2xl text-sm text-indigo-100">
          Discover concerts, conferences, and live experiences. Filter by venue, category,
          date range, or price and reserve your seats instantly.
        </p>
      </section>

      <EventSearchBar
        onSearch={handleSearch}
        onClear={loadUpcoming}
        loading={loading}
      />

      <Alert type="error" message={error} />
      <Alert type="success" message={successMessage} />

      {loading ? (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3" aria-label="Loading events">
          {[1, 2, 3].map((n) => (
            <div
              key={n}
              className="h-64 animate-pulse rounded-2xl border border-slate-200 bg-white p-6"
            />
          ))}
        </div>
      ) : events.length === 0 ? (
        <div className="rounded-2xl border border-slate-200 bg-white p-12 text-center">
          <p className="text-base font-medium text-slate-700">No upcoming events found.</p>
          <p className="mt-1 text-sm text-slate-500">
            Try adjusting your search filters or check back later.
          </p>
        </div>
      ) : (
        <div className="grid grid-cols-1 gap-6 md:grid-cols-2 lg:grid-cols-3">
          {events.map((event) => (
            <EventCard
              key={event.id}
              event={event}
              onBook={(evt) => setSelectedEvent(evt)}
            />
          ))}
        </div>
      )}

      <BookingModal
        event={selectedEvent}
        onClose={() => setSelectedEvent(null)}
        onBooked={handleBooked}
      />
    </div>
  );
}
