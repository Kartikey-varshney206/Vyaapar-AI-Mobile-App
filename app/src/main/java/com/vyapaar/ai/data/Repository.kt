package com.vyapaar.ai.data

import android.content.Context
import com.google.gson.Gson
import com.google.gson.JsonParser
import com.vyapaar.ai.BuildConfig
import com.vyapaar.ai.data.model.*
import com.vyapaar.ai.data.remote.VyapaarApi
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import okhttp3.OkHttpClient
import okhttp3.logging.HttpLoggingInterceptor
import retrofit2.HttpException
import retrofit2.Retrofit
import retrofit2.converter.gson.GsonConverterFactory
import java.util.concurrent.TimeUnit

/** Session + settings (demo login: no password, nothing secret stored). */
class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("vyapaar_session", Context.MODE_PRIVATE)
    private val _user = MutableStateFlow(load())
    val user: StateFlow<User?> = _user

    var baseUrl: String
        get() = prefs.getString("base_url", BuildConfig.DEFAULT_API_BASE_URL)!!
        set(v) = prefs.edit().putString("base_url", normalise(v)).apply()

    var testPhone: String
        get() = prefs.getString("test_phone", "") ?: ""
        set(v) = prefs.edit().putString("test_phone", v).apply()

    private fun load(): User? {
        val n = prefs.getString("name", null) ?: return null
        return User(n, prefs.getString("email", "")!!, prefs.getString("biz", "My Business")!!)
    }

    fun save(u: User) {
        prefs.edit().putString("name", u.name).putString("email", u.email).putString("biz", u.businessName).apply()
        _user.value = u
    }

    fun logout() {
        prefs.edit().remove("name").remove("email").remove("biz").apply()
        _user.value = null
    }

    companion object {
        fun normalise(v: String): String {
            var s = v.trim()
            if (!s.startsWith("http")) s = "http://$s"
            if (!s.endsWith("/")) s += "/"
            return s
        }
    }
}

/** Single repository over the backend. Errors are surfaced as readable messages. */
class VyapaarRepository(private val session: SessionStore) {
    private var cachedUrl: String? = null
    private var cached: VyapaarApi? = null

    val api: VyapaarApi
        get() {
            val url = session.baseUrl
            if (cached == null || cachedUrl != url) {
                val client = OkHttpClient.Builder()
                    .connectTimeout(10, TimeUnit.SECONDS)
                    .readTimeout(90, TimeUnit.SECONDS)
                    .addInterceptor(HttpLoggingInterceptor().apply { level = HttpLoggingInterceptor.Level.BASIC })
                    .build()
                cached = Retrofit.Builder().baseUrl(url).client(client)
                    .addConverterFactory(GsonConverterFactory.create(Gson())).build()
                    .create(VyapaarApi::class.java)
                cachedUrl = url
            }
            return cached!!
        }

    suspend fun <T> call(block: suspend VyapaarApi.() -> T): Result<T> = try {
        Result.success(api.block())
    } catch (e: CancellationException) {
        throw e
    } catch (e: HttpException) {
        val body = e.response()?.errorBody()?.string()
        val detail = runCatching { JsonParser.parseString(body).asJsonObject.get("detail").asString }.getOrNull()
        Result.failure(Exception(detail ?: "Server error ${e.code()}"))
    } catch (e: java.net.ConnectException) {
        Result.failure(Exception("Can't reach the Vyapaar backend at ${session.baseUrl}. Is it running and on the same Wi-Fi?"))
    } catch (e: java.net.SocketTimeoutException) {
        Result.failure(Exception("The backend took too long to respond. Try again."))
    } catch (e: Exception) {
        Result.failure(Exception(e.message ?: "Something went wrong"))
    }
}

class AppContainer(context: Context) {
    val appContext = context.applicationContext
    val session = SessionStore(context)
    val repo = VyapaarRepository(session)
    val excel = com.vyapaar.ai.excel.ExcelFileStore(appContext, repo)
}
