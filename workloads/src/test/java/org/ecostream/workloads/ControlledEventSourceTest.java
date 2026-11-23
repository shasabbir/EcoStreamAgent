package org.ecostream.workloads;

import static org.junit.jupiter.api.Assertions.assertEquals;

import org.junit.jupiter.api.Test;

final class ControlledEventSourceTest {
    @Test
    void eventRecordRetainsSeededIdentityFields() {
        Event event = new Event(7L, 100L, 3, "click", 123L);
        assertEquals(7L, event.eventId());
        assertEquals(3, event.key());
        assertEquals("click", event.kind());
    }
}
