package com.vyapaar.ai

import android.app.Application
import android.content.Intent
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.setContent
import androidx.activity.enableEdgeToEdge
import androidx.compose.foundation.layout.*
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.Scaffold
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.lifecycle.repeatOnLifecycle
import androidx.navigation.NavHostController
import androidx.navigation.NavType
import androidx.navigation.compose.*
import androidx.navigation.navArgument
import com.vyapaar.ai.data.AppContainer
import com.vyapaar.ai.ui.components.NavItem
import com.vyapaar.ai.ui.components.PillBottomNav
import com.vyapaar.ai.ui.screens.*
import com.vyapaar.ai.ui.theme.V
import com.vyapaar.ai.ui.theme.VyapaarTheme
import kotlinx.coroutines.isActive

class VyapaarApp : Application() {
    lateinit var container: AppContainer
    override fun onCreate() {
        super.onCreate()
        container = AppContainer(this)
    }
}

val LocalContainer = staticCompositionLocalOf<AppContainer> { error("no container") }

class MainActivity : ComponentActivity() {
    private var showingSplash by mutableStateOf(true)
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        showingSplash = savedInstanceState?.getBoolean("splash_complete") != true
        enableEdgeToEdge()
        val container = (application as VyapaarApp).container
        setContent {
            VyapaarTheme {
                CompositionLocalProvider(LocalContainer provides container) {
                    if (showingSplash) AnimatedSplash { showingSplash = false } else Root()
                }
            }
        }
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        if (intent.action == Intent.ACTION_MAIN && intent.hasCategory(Intent.CATEGORY_LAUNCHER)) showingSplash = true
    }

    override fun onSaveInstanceState(outState: Bundle) {
        outState.putBoolean("splash_complete", !showingSplash)
        super.onSaveInstanceState(outState)
    }
}

object R0 {
    const val LOGIN = "login"; const val HOME = "home"; const val AGENTS = "agents"; const val ADVISOR = "advisor"
    const val CALLS = "calls"; const val PROFILE = "profile"; const val PRICE = "price"; const val GROWTH = "growth"
    const val SUPPLIERS = "suppliers"; const val COLLECTIONS = "collections"; const val LEDGER = "ledger"; const val APPROVALS = "approvals"
    const val EXCEL = "excel"
}

private val bottomItems = listOf(
    NavItem(R0.HOME, "Home", Icons.Filled.GridView),
    NavItem(R0.AGENTS, "Agents", Icons.Filled.Hub),
    NavItem(R0.ADVISOR, "Advisor", Icons.Filled.GraphicEq),
    NavItem(R0.CALLS, "Calls", Icons.Filled.Call),
    NavItem(R0.PROFILE, "Profile", Icons.Filled.Person),
)

@Composable
fun Root() {
    val container = LocalContainer.current
    val user by container.session.user.collectAsState()
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route
    val showBar = user != null && bottomItems.any { it.route == route }

    val lifecycle = androidx.lifecycle.compose.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(user, lifecycle) {
        if (user != null) {
            lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) {
                while (kotlinx.coroutines.currentCoroutineContext().isActive) {
                    container.excel.sync()
                    kotlinx.coroutines.delay(6_000)
                }
            }
        }
    }

    Scaffold(containerColor = V.Surface, contentWindowInsets = WindowInsets(0)) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            NavHost(nav, startDestination = if (user == null) R0.LOGIN else R0.HOME) {
                composable(R0.LOGIN) { LoginScreen(onDone = { nav.navigate(R0.HOME) { popUpTo(0) } }) }
                composable(R0.HOME) { DashboardScreen(nav) }
                composable(R0.AGENTS) { AgentsScreen(nav) }
                composable(R0.ADVISOR) { AdvisorScreen(nav) }
                composable(R0.CALLS) { CallsScreen(nav) }
                composable(R0.PROFILE) { ProfileScreen(nav, onLogout = { container.session.logout(); nav.navigate(R0.LOGIN) { popUpTo(0) } }) }
                composable(R0.PRICE) { PriceAdvisorScreen(nav) }
                composable(R0.GROWTH) { GrowthScreen(nav) }
                composable(R0.SUPPLIERS) { SuppliersScreen(nav) }
                composable("supplier/{id}", listOf(navArgument("id") { type = NavType.StringType })) {
                    SupplierDetailScreen(nav, it.arguments?.getString("id") ?: "")
                }
                composable(R0.COLLECTIONS) { CollectionsScreen(nav) }
                composable("collection/{id}", listOf(navArgument("id") { type = NavType.StringType })) {
                    CollectionDetailScreen(nav, it.arguments?.getString("id") ?: "")
                }
                composable(R0.LEDGER) { LedgerScreen(nav) }
                composable(R0.APPROVALS) { ApprovalsScreen(nav) }
                composable(R0.EXCEL) { ExcelFilesScreen(nav) }
            }
            if (showBar) {
                PillBottomNav(bottomItems, route, onSelect = { r -> nav.goTab(r) }, modifier = Modifier.align(Alignment.BottomCenter))
            }
        }
    }
}

fun NavHostController.goTab(route: String) = navigate(route) {
    popUpTo(R0.HOME) { saveState = true }
    launchSingleTop = true
    restoreState = true
}
