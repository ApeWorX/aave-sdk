from collections.abc import Iterable
from decimal import Decimal
from enum import Enum
from typing import TYPE_CHECKING

from ape.types import AddressType
from ape.utils import cached_property
from ape.utils.misc import ZERO_ADDRESS
from ape_tokens import Token, TokenInstance
from pydantic import BaseModel

from . import types as aave_types

if TYPE_CHECKING:
    from ape.api import ReceiptAPI
    from ape.contracts import ContractInstance


class InterestRateMode(int, Enum):
    """V3-specific borrowing type (fixed/stable or floating/variable APR)"""

    STABLE = 1
    """Use a stable interest rate for borrowing. NOTE: Deprecated on v3.2.0+"""

    VARIABLE = 2
    """Use a variable interest rate for borrowing. Is the default."""


class ReserveConfiguration(BaseModel):
    decimals: int

    active: bool
    frozen: bool
    paused: bool
    borrowable_in_isolation: bool
    siloed_borrowing: bool
    borrowing_enabled: bool
    flashloan_enabled: bool

    borrow_cap: Decimal
    """Global limit to borrowing capacity (in reference price)"""

    supply_cap: Decimal
    debt_ceiling: Decimal

    ltv: Decimal
    reserve_factor: Decimal

    liquidation_protocol_fee: Decimal
    liquidation_threshold: Decimal
    liquidation_bonus: Decimal

    @classmethod
    def parse_raw_returndata(cls, raw: int) -> "ReserveConfiguration":
        return ReserveConfiguration(
            # mask: 0x000000000000000000000000000000000000000000000000000000000000FFFF
            ltv=Decimal(raw & 0xFFFF) / 10000,
            # mask: 0x00000000000000000000000000000000000000000000000000000000FFFF0000
            liquidation_threshold=Decimal((raw & (0xFFFF << 16)) >> 16),
            # mask: 0x0000000000000000000000000000000000000000000000000000FFFF00000000
            liquidation_bonus=Decimal((raw & (0xFFFF << 32)) >> 32),
            # mask: 0x00000000000000000000000000000000000000000000000000FF000000000000
            decimals=(raw & (0xFF << 48)) >> 48,
            # mask: 0x0000000000000000000000000000000000000000000000000100000000000000
            active=bool(raw & 0x100000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000000200000000000000
            frozen=bool(raw & 0x200000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000000400000000000000
            borrowing_enabled=bool(raw & 0x400000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000001000000000000000
            paused=bool(raw & 0x1000000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000002000000000000000
            borrowable_in_isolation=bool(raw & 0x2000000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000004000000000000000
            siloed_borrowing=bool(raw & 0x4000000000000000),
            # mask: 0x0000000000000000000000000000000000000000000000008000000000000000
            flashloan_enabled=bool(raw & 0x8000000000000000),
            # mask: 0x00000000000000000000000000000000000000000000FFFF0000000000000000
            reserve_factor=Decimal((raw & (0xFFFF << 64)) >> 64),
            # mask: 0x00000000000000000000000000000000000FFFFFFFFF00000000000000000000
            borrow_cap=Decimal((raw & (0xFFFFFFFFF << 80)) >> 80),
            # mask: 0x00000000000000000000000000FFFFFFFFF00000000000000000000000000000
            supply_cap=Decimal((raw & (0xFFFFFFFFF << 116)) >> 116),
            # mask: 0x0000000000000000000000FFFF00000000000000000000000000000000000000
            liquidation_protocol_fee=Decimal((raw & (0xFFFF << 152)) >> 152),
            # mask: 0x0FFFFFFFFFF00000000000000000000000000000000000000000000000000000
            debt_ceiling=Decimal((raw & (0x0FFFFFFFFFF << 212)) >> 212),
        )


def get_all_markets(chain_id: int) -> Iterable["Market"]:
    match chain_id:
        case 1:  # Ethereum Mainnet
            # NOTE: We have multiple of these, so give them names
            return [
                Market(
                    pool="0x87870Bca3F3fD6335C3F4ce8392D69350B4fA4E2",
                    name="Core",
                ),
                Market(
                    pool="0x4e033931ad43597d96D6bcc25c280717730B58B1",
                    name="Prime",
                ),
                Market(
                    pool="0xAe05Cd22df81871bc7cC2a04BeCfb516bFe332C8",
                    name="Horizon RWA",
                ),
                Market(
                    pool="0x0AA97c284e98396202b6A04024F5E2c65026F3c0",
                    name="Ether.FI",
                ),
            ]

        case 11155111:  # Ethereum Sepolia
            return [
                Market(pool="0x6Ae43d3271ff6888e7Fc43Fd7321a503ff738951"),
            ]

        case 42161:  # Arbitrum Mainnet
            return [
                Market(pool="0x794a61358D6845594F94dc1DB02A252b5b4814aD"),
            ]

        case 8453:  # Base Mainnet
            return [
                Market(pool="0xA238Dd80C259a72e81d7e4664a9801593F98d1c5"),
            ]

        case 146:  # Sonic Mainnet
            return [
                Market(pool="0x5362dBb1e601abF3a4c14c22ffEdA64042E5eAA3"),
            ]

        case 10:  # Optimism Mainnet
            return [
                Market(pool="0x794a61358D6845594F94dc1DB02A252b5b4814aD"),
            ]

        case _:
            raise ValueError(f"No markets on {chain_id}")


class Market(aave_types.BaseMarket):
    def __init__(self, pool: AddressType, name: str | None = None):
        self.pool_address = pool
        self.name = name

    def __repr__(self) -> str:
        if self.name:
            return f"<v3.Market pool={self.pool_address} instance='{self.name}'>"

        return f"<v3.Market pool={self.pool_address}>"

    @cached_property
    def pool(self) -> "ContractInstance":
        # TODO: Add SDK contract type loading?
        return self.chain_manager.contracts.instance_at(self.pool_address)

    @cached_property
    def ADDRESSES_PROVIDER(self) -> "ContractInstance":
        # TODO: Add SDK contract type loading?
        return self.chain_manager.contracts.instance_at(self.pool.ADDRESSES_PROVIDER())

    @cached_property
    def oracle(self) -> "ContractInstance":
        # TODO: Add SDK contract type loading?
        return self.chain_manager.contracts.instance_at(self.ADDRESSES_PROVIDER.getPriceOracle())

    @cached_property
    def data_provider(self) -> "ContractInstance":
        # TODO: Add SDK contract type loading?
        return self.chain_manager.contracts.instance_at(
            self.ADDRESSES_PROVIDER.getPoolDataProvider()
        )

    @cached_property
    def BASE_CURRENCY_UNIT(self) -> int:
        return 10**8
        # NOTE: No idea if this changes, but is immutable 10 ** 8
        #       see: `return self.oracle.BASE_CURRENCY_UNIT()`

    @property
    def assets(self) -> list[Token]:
        """Supported Assets by the Market (for deposit or withdrawal)"""
        return [Token.at(addr) for addr in self.pool.getReservesList()]

    def get_reserve_data(self, asset: aave_types.TokenType):
        """Raw, unprocessed reserve data for pool"""
        return self.pool.getReserveData(asset)

    def a_token_for(self, asset: aave_types.TokenType) -> "Token | None":
        if (address := self.get_reserve_data(asset).aTokenAddress) is ZERO_ADDRESS:
            return None

        return Token.at(address)

    def debt_token_for(
        self,
        asset: aave_types.TokenType,
        rate_type: InterestRateMode | int = InterestRateMode.VARIABLE,
    ) -> "Token | None":
        match InterestRateMode(rate_type):
            case InterestRateMode.VARIABLE:
                if (
                    address := self.get_reserve_data(asset).variableDebtTokenAddress
                ) is ZERO_ADDRESS:
                    return None

            case InterestRateMode.STABLE:
                if (address := self.get_reserve_data(asset).stableDebtTokenAddress) is ZERO_ADDRESS:
                    return None

        return Token.at(address)

    def supply_yield(self, asset: aave_types.TokenType) -> Decimal:
        reserve_data = self.get_reserve_data(asset)
        raise NotImplementedError  # TODO: derive from `reserve_data`

    def borrow_rate(
        self,
        asset: aave_types.TokenType,
        rate_type: InterestRateMode | int = InterestRateMode.VARIABLE,
    ) -> Decimal:
        """Get current borrow rate for asset, for interest rate_type (Result is ratio)"""

        reserve_data = self.get_reserve_data(asset)

        match InterestRateMode(rate_type):
            case InterestRateMode.STABLE:
                apr = reserve_data.currentStableBorrowRate
            case InterestRateMode.VARIABLE:
                apr = reserve_data.currentVariableBorrowRate

        return Decimal(apr) / 10**27

    def total_supplied(self, asset: aave_types.TokenType) -> Decimal:
        reserve_data = self.get_reserve_data(asset)
        raise NotImplementedError  # TODO: derive from `reserve_data`

    def total_borrowed(self, asset: aave_types.TokenType) -> Decimal:
        reserve_data = self.get_reserve_data(asset)
        raise NotImplementedError  # TODO: derive from `reserve_data`

    def available_liquidity(self, asset: aave_types.TokenType) -> Decimal:
        reserve_data = self.get_reserve_data(asset)
        raise NotImplementedError  # TODO: derive from `reserve_data`

    def get_reserve_config(self, asset: aave_types.TokenType) -> ReserveConfiguration:
        reserve_data = self.get_reserve_data(asset)
        return ReserveConfiguration.parse_raw_returndata(reserve_data.configuration.data)

    def utilization_rate(self, asset: aave_types.TokenType) -> Decimal:
        reserve_config = self.get_reserve_config(asset)
        raise NotImplementedError  # TODO: derive from `reserve_config`

    def max_ltv(self, asset: aave_types.TokenType) -> Decimal:
        return self.get_reserve_config(asset).ltv

    def liquidation_threshold(self, asset: aave_types.TokenType) -> Decimal:
        return self.get_reserve_config(asset).liquidation_threshold

    def liquidation_penalty(self, asset: aave_types.TokenType) -> Decimal:
        return self.get_reserve_config(asset).liquidation_bonus

    def reserve_factor(self, asset: aave_types.TokenType) -> Decimal:
        return self.get_reserve_config(asset).reserve_factor

    def is_allowed_collateral(self, asset: aave_types.TokenType) -> bool:
        reserve_config = self.get_reserve_config(asset)
        return reserve_config.active

    def is_borrowable(self, asset: aave_types.TokenType) -> bool:
        """Is given asset borrowable"""

        reserve_data = self.get_reserve_data(asset)
        return (
            reserve_data.currentStableBorrowRate > 0 or reserve_data.currentVariableBorrowRate > 0
        )

    def get_asset_price(self, asset: aave_types.TokenType) -> Decimal:
        return Decimal(self.oracle.getAssetPrice(asset)) / self.BASE_CURRENCY_UNIT

    def get_asset_info(self, asset: aave_types.TokenType) -> "AssetInfo":
        if not isinstance(asset, TokenInstance):
            asset = Token.at(self.conversion_manager.convert(asset, AddressType))

        return AssetInfo(market=self, asset=asset)

    def get_position(self, account: aave_types.UserType) -> "Position":
        return Position(market=self, account=self.conversion_manager.convert(account, AddressType))


class AssetInfo:
    def __init__(self, market: Market, asset: TokenInstance):
        self.market = market
        self.asset = asset

    @property
    def price(self) -> Decimal:
        return (
            Decimal(self.market.oracle.getAssetPrice(self.asset)) / self.market.BASE_CURRENCY_UNIT
        )

    @property
    def reserve_data(self):
        """Raw, unprocessed reserve data for pool"""
        return self.market.pool.getReserveData(self.asset)

    @property
    def a_token(self) -> "Token | None":
        if (address := self.reserve_data.aTokenAddress) is ZERO_ADDRESS:
            return None

        return Token.at(address)

    @property
    def stable_debt_token(self) -> "Token | None":
        if (address := self.reserve_data.stableDebtTokenAddress) is ZERO_ADDRESS:
            return None

        return Token.at(address)

    @property
    def stable_borrow_rate(self) -> Decimal:
        """Get current stable borrow rate for asset (Ratio, not APR)"""
        return Decimal(self.reserve_data.currentStableBorrowRate) / 10**27

    @property
    def variable_debt_token(self) -> "Token | None":
        if (address := self.reserve_data.variableDebtTokenAddress) is ZERO_ADDRESS:
            return None

        return Token.at(address)

    @property
    def variable_borrow_rate(self) -> Decimal:
        """Get current variable borrow rate for asset (Ratio, not APR)"""
        return Decimal(self.reserve_data.currentVariableBorrowRate) / 10**27

    @property
    def reserve_config(self) -> ReserveConfiguration:
        return ReserveConfiguration.parse_raw(self.reserve_data.configuration.data)

    @property
    def max_ltv(self) -> Decimal:
        return self.reserve_config.ltv

    @property
    def liquidation_threshold(self) -> Decimal:
        return self.reserve_config.liquidation_threshold

    @property
    def liquidation_penalty(self) -> Decimal:
        return self.reserve_config.liquidation_bonus

    @property
    def reserve_factor(self) -> Decimal:
        return self.reserve_config.reserve_factor

    @property
    def is_allowed_collateral(self) -> bool:
        return self.reserve_config.active

    @property
    def is_borrowable(self) -> bool:
        """Is given asset borrowable"""

        reserve_data = self.reserve_data
        return (
            reserve_data.currentStableBorrowRate > 0 or reserve_data.currentVariableBorrowRate > 0
        )


class Position(aave_types.BasePosition):
    @property
    def user_data(self):
        """Raw user account data from pool"""
        return self.market.pool.getUserAccountData(self.account)

    @property
    def total_collateral(self) -> Decimal:
        """Sum of position's total collateral value, using Oracle Price"""
        return Decimal(self.user_data.totalCollateralBase) / self.market.BASE_CURRENCY_UNIT

    @property
    def total_debt(self) -> Decimal:
        """Sum of position's total debt value, using Oracle Price"""
        return Decimal(self.user_data.totalDebtBase) / self.market.BASE_CURRENCY_UNIT

    @property
    def net_worth(self) -> Decimal:
        """Net value of account, using Oracle Price (negative implies liquidation required)"""
        return self.total_collateral - self.total_debt

    @property
    def max_ltv(self) -> Decimal:
        """Maximum LTV (loan-to-value) allowed for this position (ratio)"""
        return Decimal(self.user_data.ltv) / 10_000

    @property
    def total_borrowable(self) -> Decimal:
        """The total amount borrowable (`ltv == max_ltv`), using Oracle Price"""
        return Decimal(self.user_data.availableBorrowsBase) / self.market.BASE_CURRENCY_UNIT

    @property
    def health_factor(self) -> Decimal:
        """Current health factor of this position (liquidated below 1.0)"""
        # return self.liquidation_ltv / self.ltv
        # NOTE: Health Factor has 18 decimal units
        #       healthFactor = (avgLiquidationThreshold * WAD / totalDebtInBaseCurrency) / 100_00
        #       (10 * 18 / 8) / 2 = 18
        return Decimal(self.user_data.healthFactor) / 10**18

    @property
    def liquidation_ltv(self) -> Decimal:
        """LTV (loan-to-value) at which liquidation occurs for this position (ratio)"""
        return Decimal(self.user_data.currentLiquidationThreshold) / 10_000

    @property
    def ltv(self) -> Decimal:
        """Current actual LTV (loan-to-value) for this position (ratio)"""
        return self.total_debt / self.total_collateral

    def supplied(self, asset: aave_types.TokenType) -> Decimal:
        """Current amount of asset supplied for this position"""
        if not (a_token := self.market.a_token_for(asset)):
            return Decimal(0)

        # NOTE: aToken balance accrues as native underlying balance
        return Decimal(a_token.balanceOf(self.account)) / Decimal(10 ** a_token.decimals())

    @property
    def collateral(self) -> dict[Token, Decimal]:
        return {
            token: supplied
            for token in self.market.assets
            if (supplied := self.supplied(token)) > 0
        }

    def deposit(
        self,
        asset: aave_types.TokenType,
        amount: aave_types.TokenAmount | None = None,
        **txn_args,
    ) -> "ReceiptAPI":
        """Perform a deposit of a given amount of the specific asset, optionally on behalf of another account"""
        if not isinstance(asset, TokenInstance):
            asset = Token.at(self.conversion_manager.convert(asset, AddressType))

        sender = txn_args.get("sender") or self.account_manager.default_sender
        if amount is None:
            amount = asset.balanceOf(sender)

        elif isinstance(amount, Decimal):
            amount = int(amount * 10 ** asset.decimals())

        elif not isinstance(amount, int):
            amount = self.conversion_manager.convert(amount, int)

        # Check and handle approvals
        if asset.allowance(sender, self.market.pool) < amount:
            asset.approve(self.market.pool, amount, sender=sender)

        # Perform deposit
        return self.market.pool.supply(
            asset,
            amount,
            self.account,  # onBehalfOf is the Position's account
            0,  # referralCode # TODO: Should we figure this out?
            **txn_args,
        )

    def withdraw(
        self,
        asset: aave_types.TokenType,
        amount: aave_types.TokenAmount | None = None,
        receiver: "aave_types.UserType | None" = None,
        **txn_args,
    ) -> "ReceiptAPI":
        # Check and handle approvals
        if not isinstance(asset, TokenInstance):
            asset = Token.at(self.conversion_manager.convert(asset, AddressType))

        sender = txn_args.get("sender") or self.account_manager.default_sender
        if amount is None:
            amount = asset.balanceOf(sender)

        elif isinstance(amount, Decimal):
            amount = int(amount * 10 ** asset.decimals())

        return self.market.pool.withdraw(
            asset,
            amount,
            receiver or self.account,
            **txn_args,
        )

    def borrowed(
        self,
        asset: aave_types.TokenType,
        rate_type: InterestRateMode | int = InterestRateMode.VARIABLE,
    ) -> Decimal:
        if not (debt_token := self.market.debt_token_for(asset, rate_type=rate_type)):
            return Decimal(0)

        # NOTE: Debt token accrues as native underlying balance
        return Decimal(debt_token.balanceOf(self.account)) / Decimal(10 ** debt_token.decimals())

    @property
    def debt(self) -> dict[Token, Decimal]:
        return {
            token: borrowed
            for token in self.market.assets
            if (borrowed := self.borrowed(token)) > 0
        }

    def available(self, asset: aave_types.TokenType) -> Decimal:
        return min(
            self.market.get_reserve_config(asset).borrow_cap,
        )

    def borrow(
        self,
        asset: aave_types.TokenType,
        amount: aave_types.TokenAmount,
        rate_type: InterestRateMode | int = InterestRateMode.VARIABLE,
        on_behalf_of: "aave_types.UserType | None" = None,
        **txn_args,
    ) -> "ReceiptAPI":
        if not isinstance(asset, TokenInstance):
            asset = Token.at(self.conversion_manager.convert(asset, AddressType))

        # TODO: Check credit delegation authority for `on_behalf_of`?

        if isinstance(amount, Decimal):
            amount = int(amount * 10 ** asset.decimals())

        elif not isinstance(amount, int):
            amount = self.conversion_manager.convert(amount, int)

        # Perform deposit
        return self.market.pool.borrow(
            asset,
            amount,
            rate_type,
            0,  # referralCode # TODO: Should we figure this out?
            on_behalf_of or self.account,  # onBehalfOf could be a credit delegate
            **txn_args,
        )

    def repay(
        self,
        asset: aave_types.TokenType,
        amount: aave_types.TokenAmount | None = None,
        rate_type: InterestRateMode | int = InterestRateMode.VARIABLE,
        **txn_args,
    ) -> "ReceiptAPI":
        # Check and handle approvals
        if not isinstance(asset, TokenInstance):
            asset = Token.at(self.conversion_manager.convert(asset, AddressType))

        sender = txn_args.get("sender") or self.account_manager.default_sender
        if amount is None:
            amount = asset.balanceOf(sender)

        elif isinstance(amount, Decimal):
            amount = int(amount * 10 ** asset.decimals())

        elif not isinstance(amount, int):
            amount = self.conversion_manager.convert(amount, int)

        # Check and handle approvals
        sender = txn_args.get("sender") or self.account_manager.default_sender
        if asset.allowance(sender, self.market.pool) < amount:
            asset.approve(self.market.pool, amount, sender=sender)

        return self.market.pool.repay(
            asset,
            amount,
            rate_type,
            self.account,  # onBehalfOf is the Position's account
            **txn_args,
        )

    def liquidation_price(self, asset: aave_types.TokenType) -> Decimal:
        """
        The price of given collateral `asset` at which the position becomes liquidatable.

        NOTE: Formula assumes all other collateral assets hold their current value.
        """
        if not (collateral := self.supplied(asset)):
            raise RuntimeError(f"{asset} is not collateral held by {self.account}.")

        # NOTE: Current price, plus a (negative) adjustment term derived from ltv @ liqudation
        ltv = self.liquidation_ltv
        return self.market.get_asset_price(asset) + (
            self.total_debt - ltv * self.total_collateral
        ) / (ltv * collateral)

    def liquidate(
        self,
        collateral_asset: aave_types.TokenType,
        debt_asset: aave_types.TokenType,
        debt_amount: aave_types.TokenAmount | None = None,
        receive_underlying: bool = True,
        **txn_args,
    ) -> "ReceiptAPI":
        if not isinstance(debt_asset, TokenInstance):
            debt_asset = Token.at(self.conversion_manager.convert(debt_asset, AddressType))

        sender = txn_args.get("sender") or self.account_manager.default_sender
        if debt_amount is None:
            debt_amount = min(
                debt_asset.balanceOf(sender),
                int(self.borrowed(debt_asset) * 10 ** debt_asset.decimals()),
            )

        elif isinstance(debt_amount, Decimal):
            debt_amount = int(debt_amount * 10 ** debt_asset.decimals())

        elif not isinstance(debt_amount, int):
            debt_amount = self.conversion_manager.convert(debt_amount, int)

        # Check and handle approvals
        sender = txn_args.get("sender") or self.account_manager.default_sender
        if debt_asset.allowance(sender, self.market.pool) < debt_amount:
            debt_asset.approve(self.market.pool, debt_amount, sender=sender)

        return self.market.pool.liquidationCall(
            collateral_asset,
            debt_asset,
            self.account,
            debt_amount,
            not receive_underlying,
            **txn_args,
        )
