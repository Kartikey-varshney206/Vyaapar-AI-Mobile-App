package com.vyapaar.ai.excel

import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.SystemClock
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import com.vyapaar.ai.MainActivity
import com.vyapaar.ai.VyapaarApp
import kotlinx.coroutines.*

/** Starts only from an on-screen call action. No microphone, redial, boot loop or always-on service. */
class ExcelSyncService : Service() {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main.immediate)
    private val tracked = linkedMapOf<String, Long>()
    private var loop: Job? = null
    override fun onBind(intent: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        if (intent?.action == STOP) { stopSelf(); return START_NOT_STICKY }
        val id = intent?.getStringExtra("call_id")
        if (id.isNullOrBlank()) { stopSelf(); return START_NOT_STICKY }
        tracked[id] = SystemClock.elapsedRealtime()
        val manager = getSystemService(NotificationManager::class.java)
        manager.createNotificationChannel(NotificationChannel(CHANNEL, "Excel call updates", NotificationManager.IMPORTANCE_LOW))
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val stop = PendingIntent.getService(this, 1, Intent(this, ExcelSyncService::class.java).setAction(STOP), PendingIntent.FLAG_UPDATE_CURRENT or PendingIntent.FLAG_IMMUTABLE)
        val notification = NotificationCompat.Builder(this, CHANNEL)
            .setSmallIcon(android.R.drawable.stat_notify_sync).setContentTitle("Updating Vyapaar Excel files")
            .setContentText("Following your call; reports save after its transcript is ready.")
            .setContentIntent(open).setOngoing(true).addAction(0, "Stop sync", stop).build()
        if (Build.VERSION.SDK_INT >= 29) startForeground(ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        else startForeground(ID, notification)
        if (loop?.isActive != true) loop = scope.launch { follow() }
        return START_NOT_STICKY
    }

    private suspend fun follow() {
        val c = (application as VyapaarApp).container
        val finished = mutableMapOf<String, Int>()
        try {
            while (tracked.isNotEmpty() && isActive()) {
                if (c.session.user.value == null) break
                var terminalSeen = false
                for (id in tracked.keys.toList()) {
                    if (SystemClock.elapsedRealtime() - tracked.getValue(id) > 30 * 60_000L) { tracked.remove(id); continue }
                    c.repo.call { callStatus(id) }.onSuccess { call ->
                        if (call.status in ExcelContract.terminal && (call.status != "COMPLETED" || call.excelReady != false)) {
                            terminalSeen = true
                            // A few additional refreshes allow provider post-call analysis/transcript to arrive.
                            finished[id] = (finished[id] ?: 0) + 1
                        }
                    }
                }
                val synced = c.excel.sync()
                if (synced && terminalSeen) finished.filterValues { it >= 4 }.keys.toList().forEach { tracked.remove(it) }
                delay(6_000)
            }
        } finally { stopSelf() }
    }
    private fun isActive() = scope.coroutineContext.isActive
    override fun onTimeout(startId: Int, fgsType: Int) { stopSelf() }
    override fun onDestroy() { scope.cancel(); stopForeground(STOP_FOREGROUND_REMOVE); super.onDestroy() }

    companion object {
        private const val CHANNEL = "vyapaar_excel_sync"
        private const val ID = 1401
        private const val STOP = "com.vyapaar.ai.STOP_EXCEL_SYNC"
        fun track(context: Context, callId: String) = runCatching {
            ContextCompat.startForegroundService(context, Intent(context, ExcelSyncService::class.java).putExtra("call_id", callId))
        }
    }
}
