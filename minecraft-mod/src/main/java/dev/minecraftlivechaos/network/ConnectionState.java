package dev.minecraftlivechaos.network;

public final class ConnectionState {
    public enum Status { STOPPED, STARTING, LISTENING, STOPPING, ERROR }

    private volatile Status status = Status.STOPPED;
    private volatile String detail = "Not connected";
    private volatile int activeClients;

    public void starting() { set(Status.STARTING, "Starting local listener"); }
    public void listening() { set(Status.LISTENING, "Listening on loopback"); }
    public void stopping() { set(Status.STOPPING, "Stopping local listener"); }
    public void stopped() { activeClients = 0; set(Status.STOPPED, "Listener stopped"); }
    public void failed(String message) { set(Status.ERROR, message); }
    public Status status() { return status; }
    public String detail() { return detail; }
    public int activeClients() { return activeClients; }
    public synchronized void clientConnected() { activeClients++; }
    public synchronized void clientDisconnected() { activeClients = Math.max(0, activeClients - 1); }

    private void set(Status next, String message) {
        status = next;
        detail = message;
    }
}

