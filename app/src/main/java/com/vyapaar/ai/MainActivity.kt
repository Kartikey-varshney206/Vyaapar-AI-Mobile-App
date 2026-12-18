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
import kotlinx.coroutines.launch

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
    const val PRODUCT_PRICES = "product-prices"
    const val ONBOARDING = "onboarding"
    const val SUPPLIER_INSIGHTS = "supplier-insights"
    const val DELIVERIES = "deliveries"
}

private val bottomItems = listOf(
    NavItem(R0.HOME, "Home", Icons.Filled.GridView),
    NavItem(R0.SUPPLIERS, "Suppliers", Icons.Filled.Storefront),
    NavItem(R0.ADVISOR, "Advisor", Icons.Filled.GraphicEq),
    NavItem(R0.CALLS, "Calls", Icons.Filled.Call),
    NavItem(R0.PROFILE, "Profile", Icons.Filled.Person),
)

@Composable
fun Root() {
    val container = LocalContainer.current
    val user by container.session.user.collectAsState()
    val scope = rememberCoroutineScope()
    when (user?.role) {
        null -> LoginScreen(onDone = {})
        "supplier" -> SupplierWorkspaceScreen(onLogout = {
            scope.launch {
                try { container.repo.call { androidLogout() } }
                finally { container.session.logout() }
            }
        })
        "owner" -> OwnerNavigation(onLogout = {
            scope.launch {
                try { container.repo.call { androidLogout() } }
                finally { container.session.logout() }
            }
        })
    }
}

@Composable
private fun OwnerNavigation(onLogout: () -> Unit) {
    val container = LocalContainer.current
    val nav = rememberNavController()
    val entry by nav.currentBackStackEntryAsState()
    val route = entry?.destination?.route
    val showBar = bottomItems.any { it.route == route }

    val lifecycle = androidx.lifecycle.compose.LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(androidx.lifecycle.Lifecycle.State.RESUMED) {
            while (kotlinx.coroutines.currentCoroutineContext().isActive) {
                container.excel.sync()
                kotlinx.coroutines.delay(6_000)
            }
        }
    }

    Scaffold(containerColor = V.Surface, contentWindowInsets = WindowInsets(0)) { pad ->
        Box(Modifier.fillMaxSize().padding(pad)) {
            NavHost(nav, startDestination = R0.HOME) {
                composable(R0.HOME) { DashboardScreen(nav) }
                composable(R0.AGENTS) { AgentsScreen(nav) }
                composable(R0.ADVISOR) { AdvisorScreen(nav) }
                composable(R0.CALLS) { CallsScreen(nav) }
                composable(R0.PROFILE) { ProfileScreen(nav, onLogout = onLogout) }
                composable(R0.PRICE) { PriceAdvisorScreen(nav) }
                composable(R0.GROWTH) { GrowthScreen(nav) }
                composable(R0.SUPPLIERS) { SupplierDirectoryScreen(nav) }
                composable(R0.SUPPLIER_INSIGHTS) { SuppliersScreen(nav) }
                composable(R0.DELIVERIES) { OwnerDeliveriesScreen(nav) }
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
                composable(R0.PRODUCT_PRICES) { ProductPricesScreen(nav) }
                composable(R0.ONBOARDING) { KhataOnboardingScreen(nav) }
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
