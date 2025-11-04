package com.projectx;

import java.io.*;
import java.net.ServerSocket;
import java.net.Socket;
import java.util.concurrent.TimeUnit;

/**
 * FeedBridge
 *
 * Listens on TCP port 5678 for a Python client. Expects the Python client to send
 * the JWT token as the first line (newline terminated). After receiving the token
 * it starts the ProjectXFeed in-process and passes the socket writer so ProjectXFeed
 * can write feed messages back to Python. Also listens for commands from Python:
 *  - SUB <contractId>
 *  - UNSUB <contractId>
 *  - STOP
 */
public class FeedBridge {

    public static final int PORT = 5678;
    private volatile boolean running = true;

    public static void main(String[] args) {
        FeedBridge bridge = new FeedBridge();
        bridge.startAndWaitConnected();
    }

    public void startAndWaitConnected() {
        System.out.println("[Bridge] Listening for Python bridge on port " + PORT + "...");
        while (running) {
            try (ServerSocket server = new ServerSocket(PORT)) {
                // Block until Python client connects
                Socket client = server.accept();
                System.out.println("[Bridge] Python client connected from " + client.getRemoteSocketAddress());

                BufferedReader in = new BufferedReader(new InputStreamReader(client.getInputStream()));
                BufferedWriter out = new BufferedWriter(new OutputStreamWriter(client.getOutputStream()));

                // Read the first line: expected to be the JWT token
                String jwt = in.readLine();
                if (jwt == null || jwt.trim().isEmpty()) {
                    System.err.println("[Bridge] No JWT token received from Python. Closing connection.");
                    client.close();
                    continue;
                }
                jwt = jwt.trim();
                System.out.println("[Bridge] Received JWT token. Starting feed...");

                // Create the feed instance
                ProjectXFeed feed = new ProjectXFeed(jwt, out);

                // Start the feed in a dedicated thread
                Thread feedThread = new Thread(() -> {
                    try {
                        feed.runFeed();
                    } catch (Throwable t) {
                        System.err.println("[Bridge] ProjectXFeed threw an exception: " + t.getMessage());
                        t.printStackTrace();
                        try {
                            synchronized (out) {
                                out.write("LOG|ProjectXFeed exception: " + t.getMessage() + "\n");
                                out.flush();
                            }
                        } catch (IOException ioe) {
                            // ignore
                        }
                    }
                }, "ProjectXFeed-Thread");
                feedThread.setDaemon(true);
                feedThread.start();

                // Listen for commands from Python while client is connected
                try {
                    String line;
                    while ((line = in.readLine()) != null) {
                        line = line.trim();
                        if (line.isEmpty()) continue;

                        // Commands: SUB <id>, UNSUB <id>, STOP
                        if (line.equalsIgnoreCase("STOP")) {
                            System.out.println("[Bridge] Received STOP command from Python.");
                            feed.stop();
                            break;
                        } else if (line.toUpperCase().startsWith("SUB ")) {
                            String contractId = line.substring(4).trim();
                            feed.subscribeToContract(contractId);
                        } else if (line.toUpperCase().startsWith("UNSUB ")) {
                            String contractId = line.substring(6).trim();
                            feed.unsubscribeFromContract(contractId);
                        } else {
                            System.out.println("[Bridge] Unknown command from Python: " + line);
                        }
                    }
                } catch (IOException io) {
                    System.err.println("[Bridge] Connection IO error: " + io.getMessage());
                } finally {
                    try {
                        feed.stop();
                        client.close();
                    } catch (IOException ignored) {}
                    System.out.println("[Bridge] Python client disconnected.");
                }

            } catch (IOException e) {
                System.err.println("[Bridge] Socket server error: " + e.getMessage());
                try { TimeUnit.SECONDS.sleep(2); } catch (InterruptedException ignored) {}
            }
        }
    }
}
