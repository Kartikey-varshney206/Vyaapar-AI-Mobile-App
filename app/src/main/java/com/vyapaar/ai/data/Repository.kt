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

/** Native session token and local settings. Passwords are never saved on the phone. */
class SessionStore(context: Context) {
    private val prefs = context.getSharedPreferences("vyapaar_session", Context.MODE_PRIVATE)
    private val _user = MutableStateFlow(load())
    val user: StateFlow<User?> = _user

    var baseUrl: String
        get() = prefs.getString("base_url", BuildConfig.DEFAULT_API_BASE_URL)!!
        set(v) = prefs.edit().putString("base_url", normalise(v)).apply()

    val token: String?
        get() = prefs.getString("access_token", null)
            ?.takeIf { prefs.getString("access_origin", null) == baseUrl }

    var testPhone: String
        get() = prefs.getString("test_phone", "") ?: ""
        set(v) = prefs.edit().putString("test_phone", v).apply()

    private val khataKey get() = "khata:${user.value?.email?.trim()?.lowercase()}"

    var khataShop: KhataShop?
        get() = user.value?.let {
            val token = prefs.getString("$khataKey:token", null) ?: return null
            KhataShop(prefs.getString("$khataKey:name", "").orEmpty(), token)
        }
        set(shop) {
            if (user.value != null) {
                prefs.edit().putString("$khataKey:token", shop?.token)
                    .putString("$khataKey:name", shop?.name).apply()
            }
        }

    private fun load(): User? {
        if (token == null) return null
        val n = prefs.getString("name", null) ?: return null
        val role = prefs.getString("portal_role", null) ?: return null
        return User(n, prefs.getString("email", "")!!, prefs.getString("biz", "My Business")!!, role)
    }

    fun signIn(account: AndroidAccount) {
        val token = requireNotNull(account.token)
        val ownerEmail = prefs.getString("owner_email", null)
            ?: prefs.getString("email", null)?.takeIf { prefs.getString("portal_role", "owner") == "owner" }
            ?: "clover-owner@local.invalid"
        val email = if (account.role == "owner") ownerEmail else account.profile?.email.orEmpty()
        prefs.edit().putString("access_token", token).putString("access_origin", baseUrl).apply()
        save(User(account.name, email, account.name, account.role))
    }

    fun save(u: User) {
        val editor = prefs.edit().putString("name", u.name).putString("email", u.email)
            .putString("biz", u.businessName).putString("portal_role", u.role)
        if (u.role == "owner") editor.putString("owner_email", u.email)
        editor.apply()
        _user.value = u
    }

    fun logout() {
        prefs.edit().remove("name").remove("email").remove("biz").remove("portal_role")
            .remove("access_token").remove("access_origin").apply()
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
                    .addInterceptor { chain ->
                        val request = chain.request()
                        val token = session.token?.takeIf { session.baseUrl == url }
                        chain.proceed(if (token == null) request else request.newBuilder()
                            .header("Authorization", "Bearer $token").build())
                    }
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
        if (e.code() == 401 && session.user.value != null) session.logout()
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
