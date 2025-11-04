package com.projectx;

import com.google.gson.Gson;
import com.microsoft.signalr.HubConnection;
import com.microsoft.signalr.HubConnectionBuilder;
import com.microsoft.signalr.HubConnectionState;

import java.io.BufferedWriter;
import java.io.IOException;
import java.util.concurrent.TimeUnit;

/**
 * ProjectXFeed
 *
 * Connects to ProjectX SignalR market hub using the provided JWT token and forwards
 * GatewayQuote, GatewayTrade and GatewayDepth events to the provided BufferedWriter
 * (which typically is the socket stream back to the Python client).
 *
 * Manual reconnection loop implemented because the Java SignalR client does not expose
 * the same automatic reconnect hooks found in the .NET client.
 * 
 * Main entry point when run standalone with JWT token as command line argument.
 */
public class ProjectXFeed {

    private static final String HUB_BASE = "https://rtc.topstepx.com/hubs/market?access_token=";
    private static final Gson gson = new Gson();

    private volatile HubConnection hubConnection = null;
    private volatile boolean running = true;
    private final BufferedWriter out;
    private final String jwt;

    public ProjectXFeed(String jwt, BufferedWriter out) {
        this.jwt = jwt;
        this.out = out;
    }

    /**
     * Main method for standalone testing.
     * Usage: java -cp build;lib/* com.projectx.ProjectXFeed YOUR_JWT_TOKEN
     */
    public static void main(String[] args) {
        if (args.length < 1) {
            System.err.println("Usage: java com.projectx.ProjectXFeed <JWT_TOKEN>");
            System.exit(1);
        }
        
        String jwt = args[0];
        System.out.println("[ProjectXFeed] Starting with JWT token (length: " + jwt.length() + ")");
        
        // For standalone mode, start FeedBridge which will create ProjectXFeed internally
        FeedBridge.main(args);
    }

    /**
     * Entry point used by FeedBridge thread to run the feed lifecycle.
     */
    public void runFeed() {
        final String url = HUB_BASE + jwt;

        int retryDelaySeconds = 2;
        while (running) {
            try {
                // Build connection fresh each attempt
                hubConnection = HubConnectionBuilder.create(url).build();

                // Register handlers
                hubConnection.on("GatewayQuote", (contractId, payload) -> {
                    sendSafe("QUOTE", contractId, payload);
                }, String.class, Object.class);

                hubConnection.on("GatewayTrade", (contractId, payload) -> {
                    sendSafe("TRADE", contractId, payload);
                }, String.class, Object.class);

                hubConnection.on("GatewayDepth", (contractId, payload) -> {
                    sendSafe("DEPTH", contractId, payload);
                }, String.class, Object.class);

                // onClosed is available on the Java client to detect a server-initiated close
                hubConnection.onClosed(exception -> {
                    sendLogSafe("[Feed] Connection closed: " + (exception != null ? exception.getMessage() : "none"));
                });

                // Start the connection (blocking). This will throw if start fails.
                sendLogSafe("[Feed] Attempting to start connection...");
                hubConnection.start().blockingAwait();
                sendLogSafe("[Feed] Connected to ProjectX hub.");

                // The connection is up – stay in a loop monitoring its state.
                while (running && hubConnection.getConnectionState() == HubConnectionState.CONNECTED) {
                    TimeUnit.SECONDS.sleep(1);
                }

                // If we leave the loop because running==false, stop cleanly
                if (!running) break;

                // If disconnected unexpectedly, attempt to stop and then reconnect in outer loop
                sendLogSafe("[Feed] Connection not connected; attempting to stop and reconnect...");
                try {
                    hubConnection.stop().blockingAwait();
                } catch (Exception ignore) {}

            } catch (Exception e) {
                sendLogSafe("[Feed] Connection/start error: " + e.getMessage());
                // fall through to retry
            } finally {
                try {
                    if (hubConnection != null) {
                        try { hubConnection.stop().blockingAwait(); } catch (Exception ignored) {}
                        hubConnection = null;
                    }
                } catch (Exception ignored) {}
            }

            // Retry delay with backoff
            try {
                sendLogSafe("[Feed] Reconnecting in " + retryDelaySeconds + "s...");
                TimeUnit.SECONDS.sleep(retryDelaySeconds);
            } catch (InterruptedException ignored) {}
            // simple backoff (cap at 30s)
            if (retryDelaySeconds < 30) retryDelaySeconds = Math.min(30, retryDelaySeconds * 2);
        } // end outer while

        // Exit: ensure stopped
        try {
            if (hubConnection != null) {
                hubConnection.stop().blockingAwait();
            }
        } catch (Exception ignored) {}

        sendLogSafe("[Feed] Feed thread exiting.");
    }

    /**
     * Subscribe to a contract using documented hub methods.
     */
    public void subscribeToContract(String contractId) {
        if (hubConnection != null && hubConnection.getConnectionState() == HubConnectionState.CONNECTED) {
            try {
                hubConnection.send("SubscribeContractQuotes", contractId);
                hubConnection.send("SubscribeContractTrades", contractId);
                hubConnection.send("SubscribeContractMarketDepth", contractId);
                sendLogSafe("[Feed] Subscribed to " + contractId);
            } catch (Exception e) {
                sendLogSafe("[Feed] Subscribe error: " + e.getMessage());
            }
        } else {
            sendLogSafe("[Feed] Subscribe deferred (not connected yet): " + contractId);
        }
    }

    /**
     * Unsubscribe from a contract.
     */
    public void unsubscribeFromContract(String contractId) {
        if (hubConnection != null && hubConnection.getConnectionState() == HubConnectionState.CONNECTED) {
            try {
                hubConnection.send("UnsubscribeContractQuotes", contractId);
                hubConnection.send("UnsubscribeContractTrades", contractId);
                hubConnection.send("UnsubscribeContractMarketDepth", contractId);
                sendLogSafe("[Feed] Unsubscribed from " + contractId);
            } catch (Exception e) {
                sendLogSafe("[Feed] Unsubscribe error: " + e.getMessage());
            }
        } else {
            sendLogSafe("[Feed] Unsubscribe deferred (not connected yet): " + contractId);
        }
    }

    /**
     * Cleanly stop the feed loop and the connection.
     */
    public void stop() {
        running = false;
        try {
            if (hubConnection != null) {
                hubConnection.stop().blockingAwait();
            }
        } catch (Exception ignored) {}
    }

    // ---------------- helpers ----------------

    private void sendSafe(String type, String contractId, Object payload) {
        try {
            String json = gson.toJson(payload);
            String line = type + "|" + (contractId == null ? "" : contractId) + "|" + json + "\n";
            synchronized (out) {
                out.write(line);
                out.flush();
            }
        } catch (IOException ioe) {
            System.err.println("[Feed] Write error: " + ioe.getMessage());
        } catch (Exception e) {
            System.err.println("[Feed] Serialization error: " + e.getMessage());
        }
    }

    private void sendLogSafe(String msg) {
        try {
            synchronized (out) {
                out.write("LOG|" + msg + "\n");
                out.flush();
            }
        } catch (IOException ignored) {}
    }
}