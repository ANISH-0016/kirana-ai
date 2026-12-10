import {Apple,Baby,Beef,Beer,Brush,ChefHat,Coffee,Cookie,Croissant,CupSoda,Droplets,Flame,Milk,Package,Popcorn,Sparkles,SprayCan,Wheat} from 'lucide-react'
import type {ComponentType} from 'react'

export type Group={name:string;short:string;accent:string;wash:string;Icon:ComponentType<{size?:number;strokeWidth?:number}>}

export const GROUPS:Record<string,Group>={
  'Fruits & Vegetables':{name:'Fruits and Vegetables',short:'Produce',accent:'#16a34a',wash:'#dcfce7',Icon:Apple},
  'Atta, Rice & Dal':{name:'Atta, Rice and Dal',short:'Atta & Rice',accent:'#b45309',wash:'#fef3c7',Icon:Wheat},
  'Dairy & Breakfast':{name:'Dairy and Breakfast',short:'Dairy',accent:'#0284c7',wash:'#e0f2fe',Icon:Milk},
  'Snacks & Biscuits':{name:'Snacks and Biscuits',short:'Snacks',accent:'#d97706',wash:'#ffedd5',Icon:Cookie},
  'Instant Food':{name:'Instant Food',short:'Instant',accent:'#dc2626',wash:'#fee2e2',Icon:ChefHat},
  'Oil, Ghee & Masala':{name:'Oil, Ghee and Masala',short:'Oil & Masala',accent:'#ca8a04',wash:'#fef9c3',Icon:Flame},
  'Tea & Coffee':{name:'Tea and Coffee',short:'Tea & Coffee',accent:'#7c3aed',wash:'#ede9fe',Icon:Coffee},
  'Drinks & Beverages':{name:'Drinks and Beverages',short:'Drinks',accent:'#0891b2',wash:'#cffafe',Icon:CupSoda},
  'Personal Care':{name:'Personal Care',short:'Personal Care',accent:'#db2777',wash:'#fce7f3',Icon:Sparkles},
  'Household Essentials':{name:'Household Essentials',short:'Household',accent:'#059669',wash:'#d1fae5',Icon:SprayCan},
  'Bakery':{name:'Bakery',short:'Bakery',accent:'#a16207',wash:'#fef3c7',Icon:Croissant},
  'Spreads & Sauces':{name:'Spreads and Sauces',short:'Spreads',accent:'#e11d48',wash:'#ffe4e6',Icon:Popcorn},
}

const CATEGORY_GROUP:Record<string,string>={
  Noodles:'Instant Food',Dairy:'Dairy & Breakfast',Biscuits:'Snacks & Biscuits',Essentials:'Household Essentials',
  Flour:'Atta, Rice & Dal',Rice:'Atta, Rice & Dal',Pulses:'Atta, Rice & Dal',Oil:'Oil, Ghee & Masala',
  Tea:'Tea & Coffee',Coffee:'Tea & Coffee',Laundry:'Household Essentials',Cleaning:'Household Essentials',
  'Personal care':'Personal Care',Snacks:'Snacks & Biscuits',Bakery:'Bakery',Spreads:'Spreads & Sauces',
  Sauces:'Spreads & Sauces',Spices:'Oil, Ghee & Masala',Drinks:'Drinks & Beverages'
}

export function groupFor(category:string):Group{
  return GROUPS[CATEGORY_GROUP[category]||category]||{name:category,short:category,accent:'#059669',wash:'#d1fae5',Icon:Package}
}

export function initials(name:string){
  return name.replace(/[^A-Za-z0-9 ]/g,'').split(/\s+/).slice(0,2).map(part=>part[0]?.toUpperCase()||'').join('')
}

export const NAV_ICONS={Apple,Wheat,Milk,Cookie,ChefHat,Flame,Coffee,CupSoda,Sparkles,SprayCan,Croissant,Popcorn,Baby,Beef,Beer,Brush,Droplets,Package}
